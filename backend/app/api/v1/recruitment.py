import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.v1.auth import current_user, require_role
from app.core.config import get_settings
from app.db.dependencies import get_db
from app.models import Application, ApplicationHistory, ApplicationStatus, CandidateResume, Job, JobStatus, User, UserRole

router = APIRouter(tags=["recruitment"])

ALLOWED_TRANSITIONS = {
    ApplicationStatus.APPLIED: {ApplicationStatus.UNDER_REVIEW, ApplicationStatus.REJECTED},
    ApplicationStatus.UNDER_REVIEW: {
        ApplicationStatus.SCREENING,
        ApplicationStatus.INTERVIEW,
        ApplicationStatus.REJECTED,
    },
    ApplicationStatus.SCREENING: {
        ApplicationStatus.INTERVIEW,
        ApplicationStatus.OFFER,
        ApplicationStatus.REJECTED,
    },
    ApplicationStatus.INTERVIEW: {
        ApplicationStatus.OFFER,
        ApplicationStatus.REJECTED,
    },
    ApplicationStatus.OFFER: {ApplicationStatus.HIRED, ApplicationStatus.REJECTED},
    ApplicationStatus.HIRED: set(),
    ApplicationStatus.REJECTED: set(),
    ApplicationStatus.WITHDRAWN: set(),
}


class JobCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    company: str = Field(min_length=2, max_length=180)
    location: str = Field(min_length=2, max_length=180)
    job_category: str = Field(default="Other", min_length=2, max_length=120)
    employment_type: str = Field(min_length=2, max_length=40)
    description: str = Field(min_length=30, max_length=12000)
    required_skills: list[str] = Field(default_factory=list, max_length=30)
    experience_requirements: str | None = Field(default=None, max_length=180)
    original_url: str | None = Field(default=None, max_length=2048)

    @field_validator("required_skills")
    @classmethod
    def clean_required_skills(cls, skills: list[str]) -> list[str]:
        cleaned = [skill.strip() for skill in skills if skill.strip()]
        if any(len(skill) > 80 for skill in cleaned):
            raise ValueError("Each skill must be 80 characters or fewer")
        return list(dict.fromkeys(cleaned))

    @field_validator("original_url")
    @classmethod
    def validate_original_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return str(AnyHttpUrl(value.strip()))


class JobUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=180)
    company: str | None = Field(default=None, min_length=2, max_length=180)
    location: str | None = Field(default=None, min_length=2, max_length=180)
    job_category: str | None = Field(default=None, min_length=2, max_length=120)
    employment_type: str | None = Field(default=None, min_length=2, max_length=40)
    description: str | None = Field(default=None, min_length=30, max_length=12000)
    required_skills: list[str] | None = Field(default=None, max_length=30)
    experience_requirements: str | None = Field(default=None, max_length=180)
    original_url: str | None = Field(default=None, max_length=2048)

    @field_validator("required_skills")
    @classmethod
    def clean_required_skills(cls, skills: list[str] | None) -> list[str] | None:
        if skills is None:
            raise ValueError("Required skills must be a list")
        cleaned = [skill.strip() for skill in skills if skill.strip()]
        if any(len(skill) > 80 for skill in cleaned):
            raise ValueError("Each skill must be 80 characters or fewer")
        return list(dict.fromkeys(cleaned))

    @field_validator("original_url")
    @classmethod
    def validate_original_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return str(AnyHttpUrl(value.strip()))


class JobResponse(BaseModel):
    id: uuid.UUID
    title: str
    company: str
    location: str
    job_category: str
    employment_type: str
    description: str
    required_skills: list[str]
    experience_requirements: str | None
    original_url: str | None
    status: JobStatus
    recruiter_id: uuid.UUID

    model_config = ConfigDict(from_attributes=True)


class ApplicationCreate(BaseModel):
    job_id: uuid.UUID
    cover_letter: str = Field(default="", max_length=5000)
    include_resume: bool = False


class ApplicationStatusUpdate(BaseModel):
    status: ApplicationStatus


class ApplicationResponse(BaseModel):
    id: uuid.UUID
    job_id: uuid.UUID
    candidate_id: uuid.UUID
    cover_letter: str
    resume_filename: str | None = None
    status: ApplicationStatus
    created_at: datetime
    job: JobResponse
    candidate_name: str | None = None
    candidate_email: str | None = None
    history: list["ApplicationHistoryResponse"] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class ApplicationHistoryResponse(BaseModel):
    status: ApplicationStatus
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


@router.get("/api/v1/jobs", response_model=list[JobResponse])
def list_jobs(
    search: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=120),
    it_only: bool = Query(default=False),
    limit: int = Query(default=31, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[Job]:
    query = select(Job).where(Job.status == JobStatus.OPEN).order_by(Job.created_at.desc(), Job.id.desc())
    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.where(
            Job.title.ilike(term)
            | Job.company.ilike(term)
            | Job.location.ilike(term)
            | Job.job_category.ilike(term)
        )
    if category and category.strip():
        query = query.where(Job.job_category == category.strip())
    if it_only:
        it_patterns = (
            "software", "software development", "software engineer", "developer", "development",
            "development engineer", "sde", "devops", "data engineer", "data science",
            "quality assurance", "qa", "test engineer", "automation", "cloud engineer",
            "mlops", "machine learning", "machine learning engineer", "site reliability",
            "backend", "back end", "front end", "frontend", "full stack", "web", "database",
            "mobile", "platform", "cybersecurity", "security", "technical", "technology",
        )
        filters = []
        for pattern in it_patterns:
            filters.append(Job.title.ilike(f"%{pattern}%"))
            filters.append(Job.job_category.ilike(f"%{pattern}%"))
        query = query.where(or_(*filters))
    return list(db.scalars(query.offset(offset).limit(limit)).all())


@router.post("/api/v1/jobs", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
def create_job(
    payload: JobCreate,
    db: Session = Depends(get_db),
    recruiter: User = Depends(require_role(UserRole.RECRUITER, UserRole.PLATFORM_ADMIN)),
) -> Job:
    job = Job(recruiter_id=recruiter.id, **payload.model_dump())
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@router.get("/api/v1/recruiter/jobs", response_model=list[JobResponse])
def recruiter_jobs(
    db: Session = Depends(get_db),
    recruiter: User = Depends(require_role(UserRole.RECRUITER, UserRole.PLATFORM_ADMIN)),
) -> list[Job]:
    query = select(Job).order_by(Job.created_at.desc(), Job.id.desc())
    if recruiter.role != UserRole.PLATFORM_ADMIN:
        query = query.where(Job.recruiter_id == recruiter.id)
    return list(db.scalars(query).all())


@router.patch("/api/v1/recruiter/jobs/{job_id}", response_model=JobResponse)
def update_job(
    job_id: uuid.UUID,
    payload: JobUpdate,
    db: Session = Depends(get_db),
    recruiter: User = Depends(require_role(UserRole.RECRUITER, UserRole.PLATFORM_ADMIN)),
) -> Job:
    query = select(Job).where(Job.id == job_id)
    if recruiter.role != UserRole.PLATFORM_ADMIN:
        query = query.where(Job.recruiter_id == recruiter.id)
    job = db.scalar(query)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(job, field, value)
    db.commit()
    db.refresh(job)
    return job


@router.post("/api/v1/recruiter/jobs/{job_id}/close", response_model=JobResponse)
def close_job(
    job_id: uuid.UUID,
    db: Session = Depends(get_db),
    recruiter: User = Depends(require_role(UserRole.RECRUITER, UserRole.PLATFORM_ADMIN)),
) -> Job:
    query = select(Job).where(Job.id == job_id)
    if recruiter.role != UserRole.PLATFORM_ADMIN:
        query = query.where(Job.recruiter_id == recruiter.id)
    job = db.scalar(query)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    if job.status == JobStatus.CLOSED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Job is already closed")
    job.status = JobStatus.CLOSED
    db.commit()
    db.refresh(job)
    return job


@router.post("/api/v1/recruiter/jobs/{job_id}/reopen", response_model=JobResponse)
def reopen_job(
    job_id: uuid.UUID,
    db: Session = Depends(get_db),
    admin: User = Depends(require_role(UserRole.PLATFORM_ADMIN)),
) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    if job.status == JobStatus.OPEN:
        raise HTTPException(status.HTTP_409_CONFLICT, "Job is already open")
    job.status = JobStatus.OPEN
    db.commit()
    db.refresh(job)
    return job


@router.get("/api/v1/applications/me", response_model=list[ApplicationResponse])
def my_applications(
    db: Session = Depends(get_db),
    candidate: User = Depends(require_role(UserRole.CANDIDATE)),
) -> list[Application]:
    query = (
        select(Application)
        .options(joinedload(Application.job), joinedload(Application.history))
        .where(Application.candidate_id == candidate.id)
        .order_by(Application.created_at.desc())
    )
    return list(db.scalars(query).unique().all())


@router.post(
    "/api/v1/applications",
    response_model=ApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
def apply_for_job(
    payload: ApplicationCreate,
    db: Session = Depends(get_db),
    candidate: User = Depends(require_role(UserRole.CANDIDATE)),
) -> Application:
    job = db.get(Job, payload.job_id)
    if job is None or job.status != JobStatus.OPEN:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Open job not found")
    application = Application(
        candidate_id=candidate.id,
        job_id=job.id,
        cover_letter=payload.cover_letter.strip(),
    )
    if payload.include_resume:
        resume = db.get(CandidateResume, candidate.id)
        if resume is None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Upload a resume before choosing to attach it to your application",
            )
        resume_path = Path(get_settings().resume_storage_path) / resume.storage_key
        if not resume_path.is_file():
            raise HTTPException(status.HTTP_409_CONFLICT, "Your saved resume file is unavailable")
        application.resume_storage_key = resume.storage_key
        application.resume_filename = resume.original_filename
    db.add(application)
    try:
        db.flush()
        application.history.append(
            ApplicationHistory(
                changed_by=candidate.id,
                status=ApplicationStatus.APPLIED,
            )
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You have already applied for this job") from exc
    db.refresh(application)
    application.job = job
    return application


@router.get("/api/v1/applications/{application_id}/resume")
def download_application_resume(
    application_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> FileResponse:
    query = select(Application).join(Application.job).where(Application.id == application_id)
    if user.role == UserRole.CANDIDATE:
        query = query.where(Application.candidate_id == user.id)
    elif user.role == UserRole.RECRUITER:
        query = query.where(Job.recruiter_id == user.id)
    application = db.scalar(query)
    if application is None or application.resume_storage_key is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Application resume not found")
    path = Path(get_settings().resume_storage_path) / application.resume_storage_key
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The attached resume file is unavailable")
    extension = Path(application.resume_filename or "").suffix.lower()
    media_type = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }.get(extension, "application/octet-stream")
    return FileResponse(
        path,
        media_type=media_type,
        filename=application.resume_filename or "candidate-resume",
        content_disposition_type="attachment",
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/api/v1/recruiter/applications", response_model=list[ApplicationResponse])
def recruiter_applications(
    db: Session = Depends(get_db),
    recruiter: User = Depends(require_role(UserRole.RECRUITER, UserRole.PLATFORM_ADMIN)),
) -> list[Application]:
    query = (
        select(Application)
        .join(Application.job)
        .options(
            joinedload(Application.job),
            joinedload(Application.candidate),
            joinedload(Application.history),
        )
        .order_by(Application.created_at.desc())
    )
    if recruiter.role != UserRole.PLATFORM_ADMIN:
        query = query.where(Job.recruiter_id == recruiter.id)
    applications = list(db.scalars(query).unique().all())
    for application in applications:
        application.candidate_name = application.candidate.name
        application.candidate_email = application.candidate.email
    return applications


@router.patch("/api/v1/recruiter/applications/{application_id}", response_model=ApplicationResponse)
def update_application_status(
    application_id: uuid.UUID,
    payload: ApplicationStatusUpdate,
    db: Session = Depends(get_db),
    recruiter: User = Depends(require_role(UserRole.RECRUITER, UserRole.PLATFORM_ADMIN)),
) -> Application:
    query = (
        select(Application)
        .join(Application.job)
        .options(joinedload(Application.job), joinedload(Application.history))
        .where(Application.id == application_id)
    )
    if recruiter.role != UserRole.PLATFORM_ADMIN:
        query = query.where(Job.recruiter_id == recruiter.id)
    application = db.scalar(query)
    if application is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Application not found")
    if payload.status not in ALLOWED_TRANSITIONS[application.status]:
        raise HTTPException(status.HTTP_409_CONFLICT, "That application stage transition is not allowed")
    application.status = payload.status
    application.history.append(
        ApplicationHistory(
            changed_by=recruiter.id,
            status=payload.status,
        )
    )
    db.commit()
    db.refresh(application)
    return application


@router.post("/api/v1/applications/{application_id}/withdraw", response_model=ApplicationResponse)
def withdraw_application(
    application_id: uuid.UUID,
    db: Session = Depends(get_db),
    candidate: User = Depends(require_role(UserRole.CANDIDATE)),
) -> Application:
    application = db.scalar(
        select(Application)
        .options(joinedload(Application.job), joinedload(Application.history))
        .where(Application.id == application_id, Application.candidate_id == candidate.id)
    )
    if application is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Application not found")
    if application.status not in {
        ApplicationStatus.APPLIED,
        ApplicationStatus.UNDER_REVIEW,
        ApplicationStatus.SCREENING,
        ApplicationStatus.INTERVIEW,
    }:
        raise HTTPException(status.HTTP_409_CONFLICT, "This application can no longer be withdrawn")
    application.status = ApplicationStatus.WITHDRAWN
    application.history.append(
        ApplicationHistory(
            changed_by=candidate.id,
            status=ApplicationStatus.WITHDRAWN,
        )
    )
    db.commit()
    db.refresh(application)
    return application
