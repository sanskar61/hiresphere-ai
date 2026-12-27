# HireSphere AI

HireSphere AI is a working recruitment MVP: candidates create accounts, browse and search live job records, apply once to each opening, follow their application stages, and withdraw eligible applications. Recruiters publish or close jobs, review applicants for jobs they own, and move applications through a human-controlled pipeline. PostgreSQL stores the real records; the UI is connected to the FastAPI backend.

AI decision automation is not part of this MVP. Application stages and hiring decisions are controlled by authorized people.

## Free deployment

The repository includes `render.yaml` for a one-service Render deployment. The combined service builds the React frontend and serves it from FastAPI, runs Alembic migrations at startup, and exposes the app on HTTPS.

1. Create a free Neon PostgreSQL database and copy its connection string.
2. In Render, select **New > Blueprint** and connect this GitHub repository.
3. Set `DATABASE_URL` to the Neon PostgreSQL connection string. Render can generate `JWT_SECRET_KEY` automatically.
4. Keep `APP_ENV=production` and `OWNER_BOOTSTRAP_ENABLED=false`. Provision the first owner through the operator CLI or add a production owner provisioning workflow before launch.
5. Deploy. Render will build the Docker image, run migrations, and expose the app publicly.

The free setup has no persistent private-file disk. Profile photos and uploaded resumes are therefore not durable across free Render restarts. Use Render persistent disks or an S3-compatible service before storing real candidate files in production.

## Run locally

### Requirements

- Python 3.12 or newer
- Node.js 20 or newer and npm
- Docker Compose with a running Docker-compatible engine (Docker Desktop or Colima)

1. Copy `.env.example` to `.env`. Replace the PostgreSQL, object-storage, and signing-key development values. Generate a signing key with `openssl rand -hex 32`.
2. Start the application:

   ```sh
   docker compose up --build --detach
   docker compose exec backend alembic upgrade head
   ```

3. Open HireSphere at <http://localhost:5173>. API documentation is at <http://localhost:8766/docs>.
4. Open HireSphere. During the initial local setup, select **Set up owner** and create the owner account directly in the UI. If you already registered, enter that account's email and password to promote it. Owner setup disappears after the first owner is created. Sign in with that account on later visits.

   ```sh
   docker compose exec backend alembic upgrade head
   ```

   The one-time UI bootstrap is enabled only when `APP_ENV=development` and `OWNER_BOOTSTRAP_ENABLED=true`; production does not expose it. For local operator-managed setups, the CLI provisioning tools remain available. Candidate registration cannot grant administrator privileges.
5. From the owner workspace, manage every recruiter’s jobs and applications. Create recruiter accounts with `docker compose exec backend python -m app.create_recruiter recruiter@example.com --name "Recruiter Name"`.

The Compose stack runs PostgreSQL, Redis, the FastAPI backend, a Celery worker, the React frontend, and RustFS S3-compatible local object storage. The database is persistent in a named volume. Compose development credentials are not production credentials.

The supplied sample vacancies can be imported or refreshed under the owner account with `docker compose exec backend python -m app.seed_supplied_jobs`. The import is safe to rerun. Employer job pages can expire; listings whose supplied Amazon/IBM page was unavailable during setup are kept closed until verified and reopened by the owner. Where only an employer career portal was supplied, the link opens that portal rather than claiming to be a direct vacancy page.

To add 40 additional current India engineering vacancies, the owner can run `docker compose exec backend python -m app.import_amazon_india_jobs --dry-run` to preview them, then rerun without `--dry-run` to import. Records are fetched from Amazon Jobs' public active-listings feed, include links to the official posting and source-listed qualifications, and are attached to the platform-owner account. The importer skips existing jobs and is safe to rerun.

To broaden the catalogue to all available job types across the configured India employer feeds, run `docker compose exec backend python -m app.import_india_jobs --dry-run` to preview and `docker compose exec backend python -m app.import_india_jobs` to import. This sync uses active India listings from Amazon Jobs, Coinbase, Stripe, Cloudflare, Datadog, Meesho, and CRED; it includes all categories in each public feed, stores employer-posting URLs, deduplicates by URL, and preserves owner-closed listings. It is safe to rerun. This is coverage from these accessible public feeds, not a claim that every hiring company publishes a feed or that every job board worldwide is covered.

## Included workflows

- Candidate registration, login, logout, and authenticated account details.
- Platform owner initialized through the guarded first-run UI or operator CLI, with recruiter accounts provisioned by an operator; role authorization is derived from the database, not client input.
- One-time first-owner setup in the local development UI; automatically unavailable after an owner exists and disabled outside development.
- Public open-job search; job publishing, editing, closing, and platform-owner reopening.
- Job listings show employer, location, employment type, category, experience, skills, full descriptions, and official posting links; the job board is searchable and paginated.
- Structured required skills, optional experience requirements, and validated employer career URLs on job listings.
- Platform owner access to all recruiters' jobs and application pipelines; recruiter access remains limited to their own jobs.
- Naukri-inspired candidate profile sections for resume headline, key skills, employment, education, IT skills, projects, summary, achievements, career preferences, and personal location; profiles stay out of recruiter search unless candidates explicitly opt in.
- Candidates and the platform owner can upload, replace, and remove private JPG, PNG, or WebP profile photos (3 MB maximum). Candidate photos are shown to recruiters only when the candidate opts into profile discovery.
- Private candidate PDF/DOCX resume upload, replacement, download, and removal (5 MB maximum); resume files are stored in a backend-only Docker volume and are never exposed as static public files.
- Candidates can upload or replace their resume directly in the application form and explicitly choose whether to attach it; attached copies remain available to the applicant and the job's recruiter after the profile resume is replaced.
- Recruiter and platform-owner search of visible candidate profiles by keywords, location, and skill. Candidate email and phone are not exposed in search results.
- Candidate application submission, duplicate prevention, application history, tracking, and withdrawal.
- Recruiter-scoped applicant review and valid human-controlled application stage transitions.
- Argon2id password hashing and expiring HTTP-only, same-site session cookies.
- PostgreSQL schema managed by Alembic; liveness and database readiness checks.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/auth/register` | Register a candidate |
| POST | `/api/v1/auth/login` | Sign in |
| POST | `/api/v1/auth/logout` | End the browser session |
| GET | `/api/v1/auth/me` | Current authenticated account |
| GET | `/api/v1/jobs?search=&limit=31&offset=0` | Search and page through open jobs (search also covers categories) |
| POST | `/api/v1/jobs` | Recruiter publishes a job with optional skills, experience, and source URL |
| GET | `/api/v1/recruiter/jobs` | List the signed-in recruiter's jobs |
| PATCH | `/api/v1/recruiter/jobs/{id}` | Edit an owned job; platform owner can edit any job |
| POST | `/api/v1/recruiter/jobs/{id}/close` | Close one of the recruiter's open jobs |
| POST | `/api/v1/recruiter/jobs/{id}/reopen` | Platform owner reopens a closed job |
| POST | `/api/v1/applications` | Candidate applies to a job, optionally attaching their saved resume with explicit consent |
| GET | `/api/v1/applications/me` | Candidate tracks applications |
| GET | `/api/v1/applications/{id}/resume` | Applicant or authorized job recruiter downloads the resume attached to an application |
| POST | `/api/v1/applications/{id}/withdraw` | Candidate withdraws an eligible application |
| GET / PUT | `/api/v1/candidates/me/profile` | View or update candidate profile and visibility |
| POST / DELETE | `/api/v1/users/me/photo` | Upload/replace or remove the signed-in candidate's or platform owner's private profile photo |
| GET | `/api/v1/users/{id}/photo` | View your own photo, an opted-in candidate photo as a recruiter, or a photo as platform owner |
| GET / POST / DELETE | `/api/v1/candidates/me/resume` | View metadata, upload/replace, or remove private resume |
| GET | `/api/v1/candidates/me/resume/download` | Download the signed-in candidate's private resume |
| GET | `/api/v1/recruiter/candidates?search=&location=&skill=` | Search only candidates who opted into profile discovery |
| GET | `/api/v1/recruiter/applications` | Recruiter lists applicants for their jobs; platform owner sees all |
| PATCH | `/api/v1/recruiter/applications/{id}` | Authorized recruiter/platform owner advances or rejects an application |

Interactive API reference: <http://localhost:8766/docs>.

## Development and tests

Backend:

```sh
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
.venv/bin/pytest
```

Frontend:

```sh
cd frontend
npm ci
npm run build
```

Migrations:

```sh
docker compose exec backend alembic upgrade head
```

The backend tests exercise registration and session cookies, authentication, role checks, job publishing, duplicate applications, application history, recruiter review, candidate profile privacy, resume upload validation/access control, and allowed/denied pipeline transitions. They use an isolated SQLite database; the Compose runtime uses PostgreSQL.

## Project structure

```text
backend/app/api/v1/       Health, authentication, candidates, jobs, and applications
backend/app/models.py     SQLAlchemy users, candidate profiles/resumes, jobs, applications, and history
backend/migrations/       Alembic revisions
backend/tests/            API workflow tests
frontend/src/             Candidate and recruiter web workflows
docker-compose.yml        Local application and infrastructure services
ARCHITECTURE.md           Architecture and security boundaries
IMPLEMENTATION.md         Delivered and planned phases
```

## Current scope

This is a functional MVP, not the complete enterprise feature list. Organisation administration, email verification/password recovery, refresh-session revocation, resume text parsing, AI assistance, interviews, in-app/email notifications, analytics, audit logging, and full tenant administration remain planned. See [IMPLEMENTATION.md](IMPLEMENTATION.md).

For production, configure HTTPS, a managed secret store, private object-storage policies, CSRF defenses suited to the deployment, rate limits, email delivery, malware scanning for uploads, and organization-level tenant roles before accepting real candidate data.
