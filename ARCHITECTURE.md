# HireSphere AI architecture

## Architectural style

HireSphere AI uses a modular monolith: one versioned FastAPI application and one React web client, organized so domain modules can be developed and tested independently. PostgreSQL is the source of truth. Redis is reserved for background jobs and cache needs; Celery runs asynchronous work. RustFS provides S3-compatible private object storage for local development.

The backend owns identity, authorization, tenant context, validation, and all business decisions. The browser never supplies trusted user or organisation identity. AI outputs are decision-support evidence only; authorized people remain responsible for hiring decisions.

## Repository layout

```text
backend/
  app/
    api/v1/health.py       Versioned liveness and readiness endpoints
    api/v1/auth.py         Candidate sessions and operator-provisioned roles
    api/v1/recruitment.py  Jobs, applications, and human-controlled stages
    core/config.py         Environment-based settings
    db/base.py             SQLAlchemy declarative base
    db/session.py          Engine and session factory
    models.py              Users, jobs, applications, and status history
    create_recruiter.py    Securely prompted recruiter provisioning
    create_platform_admin.py Securely prompted owner/admin provisioning
    worker.py              Celery app and worker health task
    main.py                FastAPI application composition
  migrations/              Alembic schema revisions
  tests/                   Health, authentication, and workflow tests
frontend/
  src/                     Connected candidate and recruiter workflows
  Dockerfile               Production static-asset build
docker-compose.yml         Local app and infrastructure services
```

Domain modules will be introduced as the implementation checklist progresses. Database schema changes must be represented by Alembic revisions; do not rely on production `create_all`.

## Service boundaries

- **Web client:** presents the user interface and calls the versioned API.
- **API:** validates requests, derives authorization context from a signed HTTP-only cookie and database-backed user role, scopes recruiter operations to jobs owned by that recruiter, grants the platform owner global job/application access, and coordinates domain persistence.
- **PostgreSQL:** stores durable application and audit data with constraints and tenant-scoped access patterns.
- **Celery and Redis:** execute explicitly asynchronous operations such as resume parsing and notifications.
- **Object storage:** RustFS provides an S3-compatible service that holds private resume objects; the API grants access only after authorization.
- **AI provider adapter:** later phase, behind a provider-neutral interface; only permitted job-related evidence is sent, and outputs require human review.

## Operational checks

`GET /api/v1/health/live` reports that the API process is responsive. `GET /api/v1/health/ready` executes a database probe and returns `503` if PostgreSQL cannot be reached. Infrastructure services have Docker Compose health checks.

## Security principles

- Keep credentials in environment configuration or a managed secret store.
- Use server-derived identity and organisation membership for every protected operation.
- Keep resume storage private and validate files before processing.
- Treat uploaded documents and model output as untrusted input.
- Record every application-stage change in application history.
- Do not automate candidate ranking or hiring decisions.

## Current MVP boundaries

The MVP has candidate, recruiter, and platform administrator roles but not organization/tenant administration. Recruiter and administrator accounts are provisioned by operator commands, never by public role choice. Candidate registration creates only candidate accounts. Session cookies are HTTP-only and same-site with an eight-hour expiry; email verification, password recovery, revocable refresh tokens, rate limiting, production CSRF protections, and organization-level isolation are later hardening work. Do not treat this local MVP as production-ready for real candidate data.
