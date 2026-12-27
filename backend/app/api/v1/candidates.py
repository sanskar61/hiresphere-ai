import io
import os
import re
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.v1.auth import require_role
from app.core.config import get_settings
from app.db.dependencies import get_db
from app.models import Application, CandidateProfile, CandidateResume, User, UserRole

router = APIRouter(tags=["candidate profiles"])
MAX_RESUME_SIZE = 5 * 1024 * 1024
ALLOWED_RESUME_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


class CandidateProfileUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    headline: str = Field(default="", max_length=180)
    location: str = Field(default="", max_length=180)
    summary: str = Field(default="", max_length=5000)
    skills: list[str] = Field(default_factory=list, max_length=40)
    it_skills: list[str] = Field(default_factory=list, max_length=40)
    experience_summary: str = Field(default="", max_length=5000)
    education_summary: str = Field(default="", max_length=3000)
    projects_summary: str = Field(default="", max_length=4000)
    achievements_summary: str = Field(default="", max_length=3000)
    career_preferences: str = Field(default="", max_length=2000)
    profile_visible: bool = False

    @field_validator(
        "name",
        "headline",
        "location",
        "summary",
        "experience_summary",
        "education_summary",
        "projects_summary",
        "achievements_summary",
        "career_preferences",
    )
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("name")
    @classmethod
    def require_name(cls, value: str) -> str:
        if not value:
            raise ValueError("Name cannot be blank")
        return value

    @field_validator("skills", "it_skills")
    @classmethod
    def clean_skills(cls, skills: list[str]) -> list[str]:
        cleaned = [skill.strip() for skill in skills if skill.strip()]
        if any(len(skill) > 80 for skill in cleaned):
            raise ValueError("Each skill must be 80 characters or fewer")
        return list(dict.fromkeys(cleaned))


class CandidateProfileResponse(BaseModel):
    candidate_id: uuid.UUID
    name: str
    photo_url: str | None
    headline: str
    location: str
    summary: str
    skills: list[str]
    it_skills: list[str]
    experience_summary: str
    education_summary: str
    projects_summary: str
    achievements_summary: str
    career_preferences: str
    profile_visible: bool
    profile_completion: int
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class CandidateResumeResponse(BaseModel):
    original_filename: str
    content_type: str
    size_bytes: int
    uploaded_at: datetime

    model_config = ConfigDict(from_attributes=True)


def profile_response(candidate: User, profile: CandidateProfile | None) -> CandidateProfileResponse:
    skills = profile.skills if profile else []
    it_skills = profile.it_skills if profile else []
    experience = profile.experience_summary if profile else ""
    education = profile.education_summary if profile else ""
    projects = profile.projects_summary if profile else ""
    achievements = profile.achievements_summary if profile else ""
    preferences = profile.career_preferences if profile else ""
    completed = [
        bool(candidate.name.strip()),
        bool(candidate.photo_storage_key),
        bool(profile and profile.headline),
        bool(profile and profile.location),
        bool(profile and profile.summary),
        bool(skills),
        bool(it_skills),
        bool(experience),
        bool(education),
        bool(projects),
        bool(achievements),
        bool(preferences),
        bool(profile and profile.resume),
    ]
    return CandidateProfileResponse(
        candidate_id=candidate.id,
        name=candidate.name,
        photo_url=f"/api/v1/users/{candidate.id}/photo" if candidate.photo_storage_key else None,
        headline=profile.headline if profile else "",
        location=profile.location if profile else "",
        summary=profile.summary if profile else "",
        skills=skills,
        it_skills=it_skills,
        experience_summary=experience,
        education_summary=education,
        projects_summary=projects,
        achievements_summary=achievements,
        career_preferences=preferences,
        profile_visible=profile.profile_visible if profile else False,
        profile_completion=round(100 * sum(completed) / len(completed)),
        updated_at=profile.updated_at if profile else None,
    )


@router.get("/api/v1/candidates/me/profile", response_model=CandidateProfileResponse)
def get_my_profile(
    db: Session = Depends(get_db),
    candidate: User = Depends(require_role(UserRole.CANDIDATE)),
) -> CandidateProfileResponse:
    profile = db.get(CandidateProfile, candidate.id)
    return profile_response(candidate, profile)


@router.put("/api/v1/candidates/me/profile", response_model=CandidateProfileResponse)
def update_my_profile(
    payload: CandidateProfileUpdate,
    db: Session = Depends(get_db),
    candidate: User = Depends(require_role(UserRole.CANDIDATE)),
) -> CandidateProfileResponse:
    candidate.name = payload.name
    profile = db.get(CandidateProfile, candidate.id)
    if profile is None:
        profile = CandidateProfile(candidate_id=candidate.id)
        db.add(profile)
    for field, value in payload.model_dump(exclude={"name"}).items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(candidate)
    db.refresh(profile)
    return profile_response(candidate, profile)


@router.get("/api/v1/candidates/me/resume", response_model=CandidateResumeResponse | None)
def get_my_resume(
    db: Session = Depends(get_db),
    candidate: User = Depends(require_role(UserRole.CANDIDATE)),
) -> CandidateResume | None:
    return db.get(CandidateResume, candidate.id)


@router.post(
    "/api/v1/candidates/me/resume",
    response_model=CandidateResumeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_my_resume(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    candidate: User = Depends(require_role(UserRole.CANDIDATE)),
) -> CandidateResume:
    filename = Path(file.filename or "").name
    extension = Path(filename).suffix.lower()
    content_type = ALLOWED_RESUME_TYPES.get(extension)
    if content_type is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Upload a PDF or DOCX resume")
    content = await file.read(MAX_RESUME_SIZE + 1)
    if len(content) > MAX_RESUME_SIZE:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Resume must be 5 MB or smaller")
    valid_pdf = extension == ".pdf" and content.startswith(b"%PDF-")
    valid_docx = False
    if extension == ".docx" and content.startswith(b"PK"):
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as document:
                entries = set(document.namelist())
                valid_docx = "[Content_Types].xml" in entries and "word/document.xml" in entries
        except zipfile.BadZipFile:
            valid_docx = False
    if not valid_pdf and not valid_docx:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The file is not a valid PDF or DOCX document")

    storage_dir = Path(get_settings().resume_storage_path)
    storage_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    storage_key = f"{uuid.uuid4().hex}{extension}"
    destination = storage_dir / storage_key
    file_descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(file_descriptor, "wb") as saved_file:
        saved_file.write(content)

    try:
        profile = db.get(CandidateProfile, candidate.id)
        if profile is None:
            profile = CandidateProfile(candidate_id=candidate.id)
            db.add(profile)
            db.flush()
        existing = db.get(CandidateResume, candidate.id)
        old_storage_key = existing.storage_key if existing else None
        if existing is None:
            existing = CandidateResume(candidate_id=candidate.id)
            db.add(existing)
        safe_filename = re.sub(r"[^A-Za-z0-9._ ()-]", "_", filename)[:255] or f"resume{extension}"
        existing.original_filename = safe_filename
        existing.storage_key = storage_key
        existing.content_type = content_type
        existing.size_bytes = len(content)
        db.commit()
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    db.refresh(existing)
    if old_storage_key and not db.scalar(
        select(func.count()).select_from(Application).where(Application.resume_storage_key == old_storage_key)
    ):
        (storage_dir / old_storage_key).unlink(missing_ok=True)
    return existing


@router.get("/api/v1/candidates/me/resume/download")
def download_my_resume(
    db: Session = Depends(get_db),
    candidate: User = Depends(require_role(UserRole.CANDIDATE)),
) -> FileResponse:
    resume = db.get(CandidateResume, candidate.id)
    if resume is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Upload a resume before downloading it")
    path = Path(get_settings().resume_storage_path) / resume.storage_key
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The stored resume file is unavailable")
    return FileResponse(
        path,
        media_type=resume.content_type,
        filename=resume.original_filename,
        content_disposition_type="attachment",
        headers={"Cache-Control": "private, no-store"},
    )


@router.delete("/api/v1/candidates/me/resume", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_resume(
    db: Session = Depends(get_db),
    candidate: User = Depends(require_role(UserRole.CANDIDATE)),
) -> None:
    resume = db.get(CandidateResume, candidate.id)
    if resume is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No resume is uploaded")
    storage_key = resume.storage_key
    db.delete(resume)
    db.commit()
    if not db.scalar(
        select(func.count()).select_from(Application).where(Application.resume_storage_key == storage_key)
    ):
        (Path(get_settings().resume_storage_path) / storage_key).unlink(missing_ok=True)


@router.get("/api/v1/recruiter/candidates", response_model=list[CandidateProfileResponse])
def search_candidates(
    search: str | None = Query(default=None, max_length=120),
    location: str | None = Query(default=None, max_length=180),
    skill: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=31, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _recruiter: User = Depends(require_role(UserRole.RECRUITER, UserRole.PLATFORM_ADMIN)),
) -> list[CandidateProfileResponse]:
    query = (
        select(User, CandidateProfile)
        .join(CandidateProfile, CandidateProfile.candidate_id == User.id)
        .options(selectinload(CandidateProfile.resume))
        .where(CandidateProfile.profile_visible.is_(True))
        .order_by(CandidateProfile.updated_at.desc(), User.id)
    )
    if location and location.strip():
        query = query.where(CandidateProfile.location.ilike(f"%{location.strip()}%"))
    if skill and skill.strip():
        skill_term = f"%{skill.strip()}%"
        query = query.where(
            or_(
                cast(CandidateProfile.skills, String).ilike(skill_term),
                cast(CandidateProfile.it_skills, String).ilike(skill_term),
            )
        )
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            or_(
                User.name.ilike(term),
                CandidateProfile.headline.ilike(term),
                CandidateProfile.summary.ilike(term),
                CandidateProfile.experience_summary.ilike(term),
                CandidateProfile.education_summary.ilike(term),
                cast(CandidateProfile.skills, String).ilike(term),
                cast(CandidateProfile.it_skills, String).ilike(term),
            )
        )
    records = db.execute(query.offset(offset).limit(limit)).all()
    return [profile_response(candidate, profile) for candidate, profile in records]
