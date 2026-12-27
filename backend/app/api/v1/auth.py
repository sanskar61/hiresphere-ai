import uuid
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from pwdlib import PasswordHash
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.dependencies import get_db
from app.models import User, UserRole

router = APIRouter(prefix="/auth", tags=["authentication"])
password_hash = PasswordHash.recommended()
SESSION_DURATION = timedelta(hours=8)


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    id: uuid.UUID
    name: str
    email: EmailStr
    role: UserRole
    photo_url: str | None = None

    model_config = ConfigDict(from_attributes=True)


class BootstrapStatus(BaseModel):
    available: bool


def current_user(
    session_token: str | None = Cookie(default=None, alias=get_settings().session_cookie_name),
    db: Session = Depends(get_db),
) -> User:
    settings = get_settings()
    if not session_token or not settings.jwt_secret_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    try:
        claims = jwt.decode(session_token, settings.jwt_secret_key, algorithms=["HS256"])
        subject = claims.get("sub")
        user = db.get(User, uuid.UUID(subject)) if isinstance(subject, str) else None
    except (jwt.InvalidTokenError, ValueError, TypeError):
        user = None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    return user


def require_role(*roles: UserRole):
    def role_dependency(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This account cannot perform this action")
        return user

    return role_dependency


def set_session_cookie(response: Response, user: User) -> None:
    settings = get_settings()
    if len(settings.jwt_secret_key) < 32:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Session signing is not configured")
    token = jwt.encode(
        {
            "sub": str(user.id),
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + SESSION_DURATION,
        },
        settings.jwt_secret_key,
        algorithm="HS256",
    )
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        httponly=True,
        secure=settings.app_env == "production",
        samesite="lax",
        max_age=int(SESSION_DURATION.total_seconds()),
        path="/",
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, response: Response, db: Session = Depends(get_db)) -> User:
    if len(get_settings().jwt_secret_key) < 32:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Session signing is not configured")
    user = User(
        name=payload.name.strip(),
        email=str(payload.email).lower(),
        password_hash=password_hash.hash(payload.password),
        role=UserRole.CANDIDATE,
    )
    if not user.name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Name cannot be blank")
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists") from exc
    db.refresh(user)
    set_session_cookie(response, user)
    return user


@router.get("/bootstrap-status", response_model=BootstrapStatus)
def owner_bootstrap_status(db: Session = Depends(get_db)) -> BootstrapStatus:
    settings = get_settings()
    available = settings.owner_bootstrap_enabled and settings.app_env == "development"
    if available:
        available = db.scalar(select(User.id).where(User.role == UserRole.PLATFORM_ADMIN).limit(1)) is None
    return BootstrapStatus(available=available)


@router.post("/bootstrap-owner", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def bootstrap_owner(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> User:
    settings = get_settings()
    if not settings.owner_bootstrap_enabled or settings.app_env != "development":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Owner setup is not available")
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(724913820164)"))
    if db.scalar(select(User.id).where(User.role == UserRole.PLATFORM_ADMIN).limit(1)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "The platform owner account has already been set up")
    name = payload.name.strip()
    if not name:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Name cannot be blank")
    email = str(payload.email).lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is not None and not password_hash.verify(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    if user is None:
        user = User(
            name=name,
            email=email,
            password_hash=password_hash.hash(payload.password),
            role=UserRole.PLATFORM_ADMIN,
        )
        db.add(user)
    else:
        user.name = name
        user.role = UserRole.PLATFORM_ADMIN
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists") from exc
    db.refresh(user)
    set_session_cookie(response, user)
    return user


@router.post("/login", response_model=UserResponse)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> User:
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()))
    if user is None or not password_hash.verify(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    set_session_cookie(response, user)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> Response:
    response.delete_cookie(
        key=get_settings().session_cookie_name,
        httponly=True,
        secure=get_settings().app_env == "production",
        samesite="lax",
        path="/",
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(current_user)) -> User:
    return user
