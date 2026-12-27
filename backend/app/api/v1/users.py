import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.v1.auth import current_user, require_role
from app.core.config import get_settings
from app.db.dependencies import get_db
from app.models import CandidateProfile, User, UserRole

router = APIRouter(tags=["user profile photos"])
MAX_PHOTO_SIZE = 3 * 1024 * 1024
ALLOWED_PHOTO_TYPES = {
    ".jpg": ("image/jpeg", lambda content: content.startswith(b"\xff\xd8\xff")),
    ".jpeg": ("image/jpeg", lambda content: content.startswith(b"\xff\xd8\xff")),
    ".png": ("image/png", lambda content: content.startswith(b"\x89PNG\r\n\x1a\n")),
    ".webp": ("image/webp", lambda content: content.startswith(b"RIFF") and content[8:12] == b"WEBP"),
}


@router.post("/api/v1/users/me/photo", status_code=status.HTTP_200_OK)
async def upload_profile_photo(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.CANDIDATE, UserRole.PLATFORM_ADMIN)),
) -> dict[str, str]:
    extension = Path(file.filename or "").suffix.lower()
    photo_type = ALLOWED_PHOTO_TYPES.get(extension)
    if photo_type is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a JPG, PNG, or WebP image")
    content = await file.read(MAX_PHOTO_SIZE + 1)
    if len(content) > MAX_PHOTO_SIZE:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Profile photo must be 3 MB or smaller")
    content_type, validate_signature = photo_type
    if not validate_signature(content):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The file is not a valid image of the selected type")

    photo_dir = Path(get_settings().resume_storage_path) / "profile_photos"
    photo_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    storage_key = f"{uuid.uuid4().hex}{extension}"
    destination = photo_dir / storage_key
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "wb") as saved_file:
        saved_file.write(content)

    old_storage_key = user.photo_storage_key
    try:
        user.photo_storage_key = storage_key
        user.photo_content_type = content_type
        db.commit()
    except Exception:
        db.rollback()
        destination.unlink(missing_ok=True)
        raise
    if old_storage_key:
        (photo_dir / old_storage_key).unlink(missing_ok=True)
    return {"photo_url": f"/api/v1/users/{user.id}/photo"}


@router.delete("/api/v1/users/me/photo", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile_photo(
    db: Session = Depends(get_db),
    user: User = Depends(require_role(UserRole.CANDIDATE, UserRole.PLATFORM_ADMIN)),
) -> None:
    if not user.photo_storage_key:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No profile photo is uploaded")
    storage_key = user.photo_storage_key
    user.photo_storage_key = None
    user.photo_content_type = None
    db.commit()
    (Path(get_settings().resume_storage_path) / "profile_photos" / storage_key).unlink(missing_ok=True)


@router.get("/api/v1/users/{user_id}/photo")
def get_profile_photo(
    user_id: uuid.UUID,
    db: Session = Depends(get_db),
    viewer: User = Depends(current_user),
) -> FileResponse:
    target = db.get(User, user_id)
    if target is None or not target.photo_storage_key:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile photo not found")
    if viewer.id != target.id:
        can_view = viewer.role == UserRole.PLATFORM_ADMIN
        if viewer.role == UserRole.RECRUITER and target.role == UserRole.CANDIDATE:
            profile = db.get(CandidateProfile, target.id)
            can_view = bool(profile and profile.profile_visible)
        if not can_view:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile photo not found")
    path = Path(get_settings().resume_storage_path) / "profile_photos" / target.photo_storage_key
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile photo file is unavailable")
    return FileResponse(
        path,
        media_type=target.photo_content_type or "application/octet-stream",
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
