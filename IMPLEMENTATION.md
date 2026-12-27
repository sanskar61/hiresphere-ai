# Implementation checklist

## Phase 1 — foundation

- [x] Establish repository layout and architecture.
- [x] Configure React, TypeScript, Vite, Tailwind CSS, and an API client.
- [x] Configure FastAPI, SQLAlchemy, PostgreSQL, and Alembic.
- [x] Add PostgreSQL, Redis, Celery, and S3-compatible object storage to local Compose.
- [x] Add API liveness/readiness checks and an automated backend test.
- [x] Add container definitions and a backend CI workflow.

## Phase 2 — candidate and recruiter MVP

- [x] Add candidate registration, login/logout, Argon2id password hashing, and HTTP-only session cookies.
- [x] Restrict recruiter-account provisioning to the operator CLI.
- [x] Add a CLI-provisioned platform owner role with access to all jobs and applications.
- [x] Add recruiter-owned jobs and public job search.
- [x] Let recruiters edit/close jobs they own; allow the platform owner to manage and reopen any job.
- [x] Add structured job skills, experience requirements, and validated official career URLs to job management and listings.
- [x] Import the owner-provided sample job listings, preserving unspecified details and unavailable roles as closed.
- [x] Add searchable job categories and sync current India listings across all categories from public employer feeds.
- [x] Add candidate profile editing and opt-in recruiter candidate search by keyword, location, and skills.
- [x] Add candidate application submission, duplicate prevention, tracking, and withdrawal.
- [x] Record application-stage history and enforce human-authorized transitions.
- [x] Connect candidate and recruiter screens to persistent API records.
- [x] Cover authentication and core recruitment workflow behavior with backend tests.

## Planned phases

- [ ] Email verification, recovery, revocable refresh sessions, rate limits, and production CSRF protections.
- [ ] Organisation-scoped user/role administration.
- [ ] Candidate profile and private resume upload.
- [ ] Structured job requirements beyond skills/experience, and richer candidate search.
- [ ] Organization-scoped authorization and audit logging.
- [ ] Resume parsing and explainable, evidence-based AI assistance.
- [ ] Interview scheduling, structured feedback, and notifications.
- [ ] Privacy-conscious recruitment analytics.
- [ ] Expanded integration and end-to-end coverage.
- [ ] Production deployment, observability, and security documentation.

Each phase should add its database migration, API and UI behavior, access controls, and focused automated tests before proceeding.
