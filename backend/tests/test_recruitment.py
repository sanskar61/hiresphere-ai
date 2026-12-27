import io
import zipfile


def register_candidate(client, email="candidate@example.com"):
    return client.post(
        "/api/v1/auth/register",
        json={"name": "Casey Candidate", "email": email, "password": "secure-password-123"},
    )


def create_recruiter(client, email="recruiter@example.com"):
    from pwdlib import PasswordHash

    from app.db.dependencies import get_db
    from app.models import User, UserRole

    db_dependency = client.app.dependency_overrides[get_db]
    with next(db_dependency()) as db:
        db.add(
            User(
                name="Riley Recruiter",
                email=email,
                password_hash=PasswordHash.recommended().hash("recruiter-password-123"),
                role=UserRole.RECRUITER,
            )
        )
        db.commit()
        return db.query(User).filter_by(email=email).one().id


def create_platform_admin(client, email="owner@example.com"):
    from pwdlib import PasswordHash

    from app.db.dependencies import get_db
    from app.models import User, UserRole

    db_dependency = client.app.dependency_overrides[get_db]
    with next(db_dependency()) as db:
        db.add(
            User(
                name="Platform Owner",
                email=email,
                password_hash=PasswordHash.recommended().hash("owner-password-123"),
                role=UserRole.PLATFORM_ADMIN,
            )
        )
        db.commit()


def login(client, email, password="recruiter-password-123"):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_candidate_registration_login_and_me(client):
    response = register_candidate(client)
    assert response.status_code == 201
    assert response.json()["role"] == "candidate"
    assert "httponly" in response.headers["set-cookie"].lower()

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "candidate@example.com"

    client.post("/api/v1/auth/logout")
    assert login(client, "candidate@example.com", "secure-password-123").status_code == 200


def test_duplicate_registration_and_invalid_password_are_rejected(client):
    assert register_candidate(client).status_code == 201
    assert register_candidate(client).status_code == 409
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "candidate@example.com", "password": "incorrect-password"},
    ).status_code == 401


def test_candidate_applies_once_and_tracks_application(client):
    recruiter_id = create_recruiter(client)
    recruiter_login = login(client, "recruiter@example.com")
    assert recruiter_login.status_code == 200

    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Python API Engineer",
            "company": "Northstar",
            "location": "Remote",
            "employment_type": "Full-time",
            "description": "Build and maintain reliable APIs for our customer-facing products.",
        },
    )
    assert job.status_code == 201
    assert job.json()["recruiter_id"] == str(recruiter_id)
    job_id = job.json()["id"]

    client.post("/api/v1/auth/logout")
    assert register_candidate(client).status_code == 201
    assert client.get("/api/v1/jobs").json()[0]["id"] == job_id
    application = client.post(
        "/api/v1/applications",
        json={"job_id": job_id, "cover_letter": "I have built production Python services."},
    )
    assert application.status_code == 201
    assert application.json()["status"] == "applied"
    assert [entry["status"] for entry in application.json()["history"]] == ["applied"]
    assert client.post("/api/v1/applications", json={"job_id": job_id}).status_code == 409
    assert len(client.get("/api/v1/applications/me").json()) == 1
    withdrawn = client.post(f"/api/v1/applications/{application.json()['id']}/withdraw")
    assert withdrawn.status_code == 200
    assert withdrawn.json()["status"] == "withdrawn"
    assert [entry["status"] for entry in withdrawn.json()["history"]] == ["applied", "withdrawn"]


def test_recruiter_reviews_only_their_applications_and_moves_stages(client):
    create_recruiter(client)
    assert login(client, "recruiter@example.com").status_code == 200
    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Developer",
            "company": "Northstar",
            "location": "Remote",
            "employment_type": "Full-time",
            "description": "Design, build, and operate API services used by our customers.",
        },
    ).json()
    client.post("/api/v1/auth/logout")
    assert register_candidate(client).status_code == 201
    application = client.post("/api/v1/applications", json={"job_id": job["id"]}).json()

    client.post("/api/v1/auth/logout")
    assert login(client, "recruiter@example.com").status_code == 200
    applications = client.get("/api/v1/recruiter/applications")
    assert applications.status_code == 200
    assert applications.json()[0]["candidate_email"] == "candidate@example.com"

    moved = client.patch(
        f"/api/v1/recruiter/applications/{application['id']}",
        json={"status": "under_review"},
    )
    assert moved.status_code == 200
    assert moved.json()["status"] == "under_review"
    assert [entry["status"] for entry in moved.json()["history"]] == ["applied", "under_review"]
    invalid_transition = client.patch(
        f"/api/v1/recruiter/applications/{application['id']}",
        json={"status": "hired"},
    )
    assert invalid_transition.status_code == 409


def test_candidates_cannot_create_jobs_or_read_recruiter_applications(client):
    assert register_candidate(client).status_code == 201
    assert client.get("/api/v1/recruiter/applications").status_code == 403
    assert client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Developer",
            "company": "Northstar",
            "location": "Remote",
            "employment_type": "Full-time",
            "description": "Design, build, and operate API services used by our customers.",
        },
    ).status_code == 403


def test_recruiter_job_access_is_owner_scoped_and_jobs_can_be_closed(client):
    create_recruiter(client, "first-recruiter@example.com")
    assert login(client, "first-recruiter@example.com").status_code == 200
    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Platform Engineer",
            "company": "Northstar",
            "location": "Remote",
            "employment_type": "Full-time",
            "description": "Operate production infrastructure and improve platform reliability.",
        },
    )
    assert job.status_code == 201
    job_id = job.json()["id"]

    create_recruiter(client, "second-recruiter@example.com")
    client.post("/api/v1/auth/logout")
    assert login(client, "second-recruiter@example.com").status_code == 200
    assert client.get("/api/v1/recruiter/jobs").json() == []
    assert client.post(f"/api/v1/recruiter/jobs/{job_id}/close").status_code == 404

    client.post("/api/v1/auth/logout")
    assert login(client, "first-recruiter@example.com").status_code == 200
    closed = client.post(f"/api/v1/recruiter/jobs/{job_id}/close")
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"
    assert client.get("/api/v1/jobs").json() == []
    assert client.post(f"/api/v1/recruiter/jobs/{job_id}/close").status_code == 409
    client.post("/api/v1/auth/logout")
    assert register_candidate(client).status_code == 201
    assert client.post("/api/v1/applications", json={"job_id": job_id}).status_code == 404


def test_platform_admin_can_manage_all_jobs_and_applications(client):
    create_recruiter(client)
    assert login(client, "recruiter@example.com").status_code == 200
    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Platform Engineer",
            "company": "Northstar",
            "location": "Remote",
            "employment_type": "Full-time",
            "description": "Operate production infrastructure and improve platform reliability.",
        },
    ).json()
    client.post("/api/v1/auth/logout")
    assert register_candidate(client).status_code == 201
    application = client.post("/api/v1/applications", json={"job_id": job["id"]}).json()

    client.post("/api/v1/auth/logout")
    create_platform_admin(client)
    assert login(client, "owner@example.com", "owner-password-123").status_code == 200
    assert client.get("/api/v1/auth/me").json()["role"] == "platform_admin"
    assert any(item["id"] == job["id"] for item in client.get("/api/v1/recruiter/jobs").json())

    updated = client.patch(
        f"/api/v1/recruiter/jobs/{job['id']}",
        json={
            "title": "Senior Platform Engineer",
            "required_skills": [" Python ", "FastAPI", "Python"],
            "experience_requirements": "3+ years",
            "original_url": "https://careers.example.com/jobs/123",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Senior Platform Engineer"
    assert updated.json()["required_skills"] == ["Python", "FastAPI"]
    assert updated.json()["experience_requirements"] == "3+ years"
    assert updated.json()["original_url"] == "https://careers.example.com/jobs/123"
    assert client.patch(
        f"/api/v1/recruiter/jobs/{job['id']}",
        json={"original_url": "javascript:alert(1)"},
    ).status_code == 422

    applications = client.get("/api/v1/recruiter/applications")
    assert applications.status_code == 200
    assert any(item["id"] == application["id"] for item in applications.json())
    moved = client.patch(
        f"/api/v1/recruiter/applications/{application['id']}",
        json={"status": "under_review"},
    )
    assert moved.status_code == 200
    assert [entry["status"] for entry in moved.json()["history"]] == ["applied", "under_review"]

    assert client.post(f"/api/v1/recruiter/jobs/{job['id']}/close").json()["status"] == "closed"
    reopened = client.post(f"/api/v1/recruiter/jobs/{job['id']}/reopen")
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "open"


def test_public_registration_cannot_assign_platform_admin_role(client):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "name": "Untrusted User",
            "email": "untrusted@example.com",
            "password": "secure-password-123",
            "role": "platform_admin",
        },
    )
    assert response.status_code == 201
    assert response.json()["role"] == "candidate"


def test_owner_can_be_created_once_through_the_first_run_ui_endpoint(client):
    assert client.get("/api/v1/auth/bootstrap-status").json() == {"available": True}
    response = client.post(
        "/api/v1/auth/bootstrap-owner",
        json={"name": "First Owner", "email": "first-owner@example.com", "password": "owner-password-123"},
    )
    assert response.status_code == 201
    assert response.json()["role"] == "platform_admin"
    assert "httponly" in response.headers["set-cookie"].lower()
    assert client.get("/api/v1/auth/me").json()["role"] == "platform_admin"
    assert client.get("/api/v1/auth/bootstrap-status").json() == {"available": False}
    assert client.post(
        "/api/v1/auth/bootstrap-owner",
        json={"name": "Second Owner", "email": "second-owner@example.com", "password": "owner-password-456"},
    ).status_code == 409


def test_existing_account_can_claim_owner_only_with_its_current_password(client):
    assert register_candidate(client, "claim-owner@example.com").status_code == 201
    wrong_password = client.post(
        "/api/v1/auth/bootstrap-owner",
        json={"name": "Platform Owner", "email": "claim-owner@example.com", "password": "not-the-account-password"},
    )
    assert wrong_password.status_code == 401
    assert client.get("/api/v1/auth/me").json()["role"] == "candidate"

    promoted = client.post(
        "/api/v1/auth/bootstrap-owner",
        json={
            "name": "Platform Owner",
            "email": "claim-owner@example.com",
            "password": "secure-password-123",
        },
    )
    assert promoted.status_code == 201
    assert promoted.json()["role"] == "platform_admin"


def test_owner_setup_is_hidden_when_disabled(client, monkeypatch):
    from app.core.config import Settings

    monkeypatch.setattr(
        "app.api.v1.auth.get_settings",
        lambda: Settings(
            jwt_secret_key="test-signing-key-with-at-least-thirty-two-characters",
            owner_bootstrap_enabled=False,
        ),
    )
    assert client.get("/api/v1/auth/bootstrap-status").json() == {"available": False}
    assert client.post(
        "/api/v1/auth/bootstrap-owner",
        json={"name": "Blocked Owner", "email": "blocked@example.com", "password": "owner-password-789"},
    ).status_code == 404


def test_job_category_can_be_searched_and_edited_by_owner(client):
    create_platform_admin(client)
    assert login(client, "owner@example.com", "owner-password-123").status_code == 200
    response = client.post(
        "/api/v1/jobs",
        json={
            "title": "Product Designer",
            "company": "Northstar",
            "location": "Bengaluru, Karnataka",
            "job_category": "Design",
            "employment_type": "Full-time",
            "description": "Work with customers to design and improve accessible product experiences.",
        },
    )
    assert response.status_code == 201
    assert response.json()["job_category"] == "Design"
    second = client.post(
        "/api/v1/jobs",
        json={
            "title": "Quality Engineer",
            "company": "Northstar",
            "location": "Bengaluru, Karnataka",
            "job_category": "Design",
            "employment_type": "Full-time",
            "description": "Work with customers to design and improve accessible product experiences.",
        },
    )
    assert second.status_code == 201
    first_page = client.get("/api/v1/jobs?category=Design&limit=1&offset=0").json()
    second_page = client.get("/api/v1/jobs?category=Design&limit=1&offset=1").json()
    assert len(first_page) == len(second_page) == 1
    assert first_page[0]["id"] != second_page[0]["id"]
    assert client.get("/api/v1/jobs?category=Design&limit=101").status_code == 422
    updated = client.patch(
        f"/api/v1/recruiter/jobs/{response.json()['id']}",
        json={"job_category": "User Experience Design"},
    )
    assert updated.status_code == 200
    assert updated.json()["job_category"] == "User Experience Design"


def test_india_feed_location_filter_does_not_match_indiana():
    from app.import_india_jobs import experience_from, is_india_location, skills_from

    assert is_india_location("Remote - India")
    assert is_india_location("Bengaluru, Karnataka")
    assert is_india_location("Multiple locations, Tamil Nadu")
    assert not is_india_location("Indiana, USA")
    assert experience_from("Requires 4+ years building test automation.") == "4+ years"
    assert skills_from("Test automation, scripting, debugging, and test planning.") == [
        "Test automation",
        "Scripting",
        "Debugging",
        "Test planning",
    ]


def test_candidate_profile_is_private_until_opted_in_and_search_is_recruiter_only(client):
    assert register_candidate(client).status_code == 201
    own_profile = client.get("/api/v1/candidates/me/profile")
    assert own_profile.status_code == 200
    assert own_profile.json()["profile_visible"] is False
    assert own_profile.json()["skills"] == []

    saved = client.put(
        "/api/v1/candidates/me/profile",
        json={
            "name": "Casey Candidate",
            "headline": "Senior Python Engineer",
            "location": "Bengaluru, Karnataka",
            "summary": "Builds reliable backend services and public APIs.",
            "skills": [" Python ", "FastAPI", "PostgreSQL", "Python"],
            "experience_summary": "Five years building production software.",
            "education_summary": "Bachelor of Engineering",
            "profile_visible": True,
        },
    )
    assert saved.status_code == 200
    assert saved.json()["skills"] == ["Python", "FastAPI", "PostgreSQL"]
    assert saved.json()["profile_visible"] is True
    assert "email" not in saved.json()

    client.post("/api/v1/auth/logout")
    assert client.get("/api/v1/recruiter/candidates").status_code == 401
    assert login(client, "candidate@example.com", "secure-password-123").status_code == 200
    assert client.get("/api/v1/recruiter/candidates").status_code == 403

    client.post("/api/v1/auth/logout")
    create_recruiter(client)
    assert login(client, "recruiter@example.com", "recruiter-password-123").status_code == 200
    results = client.get("/api/v1/recruiter/candidates?search=backend&location=Bengaluru&skill=FastAPI")
    assert results.status_code == 200
    assert len(results.json()) == 1
    assert results.json()[0]["headline"] == "Senior Python Engineer"
    assert client.get("/api/v1/recruiter/candidates?skill=Ruby").json() == []

    assert client.put(
        "/api/v1/candidates/me/profile",
        json={"name": "Casey Candidate"},
    ).status_code == 403


def test_candidate_resume_upload_replace_download_and_delete_are_private(client, monkeypatch, tmp_path):
    from app.core.config import Settings

    monkeypatch.setattr(
        "app.api.v1.candidates.get_settings",
        lambda: Settings(
            jwt_secret_key="test-signing-key-with-at-least-thirty-two-characters",
            owner_bootstrap_enabled=True,
            resume_storage_path=str(tmp_path),
        ),
    )
    assert register_candidate(client).status_code == 201
    upload = client.post(
        "/api/v1/candidates/me/resume",
        files={"file": ("my-resume.pdf", b"%PDF-1.4\ncandidate resume", "application/pdf")},
    )
    assert upload.status_code == 201
    assert upload.json()["original_filename"] == "my-resume.pdf"
    assert upload.json()["size_bytes"] == len(b"%PDF-1.4\ncandidate resume")
    stored_files = list(tmp_path.iterdir())
    assert len(stored_files) == 1
    assert stored_files[0].name != "my-resume.pdf"
    assert client.get("/api/v1/candidates/me/profile").json()["profile_completion"] > 0

    downloaded = client.get("/api/v1/candidates/me/resume/download")
    assert downloaded.status_code == 200
    assert downloaded.content == b"%PDF-1.4\ncandidate resume"
    assert downloaded.headers["cache-control"] == "private, no-store"

    client.post("/api/v1/auth/logout")
    create_recruiter(client)
    assert login(client, "recruiter@example.com", "recruiter-password-123").status_code == 200
    assert client.get("/api/v1/candidates/me/resume").status_code == 403
    assert client.get("/api/v1/candidates/me/resume/download").status_code == 403

    client.post("/api/v1/auth/logout")
    assert login(client, "candidate@example.com", "secure-password-123").status_code == 200
    replacement = client.post(
        "/api/v1/candidates/me/resume",
        files={"file": ("updated.pdf", b"%PDF-1.7\nupdated resume", "application/pdf")},
    )
    assert replacement.status_code == 201
    assert replacement.json()["original_filename"] == "updated.pdf"
    assert len(list(tmp_path.iterdir())) == 1
    assert client.get("/api/v1/candidates/me/resume/download").content == b"%PDF-1.7\nupdated resume"

    assert client.post(
        "/api/v1/candidates/me/resume",
        files={"file": ("resume.exe", b"%PDF-invalid", "application/octet-stream")},
    ).status_code == 415
    assert client.post(
        "/api/v1/candidates/me/resume",
        files={"file": ("resume.pdf", b"not a pdf", "application/pdf")},
    ).status_code == 422
    too_large = b"%PDF-1.4" + (b"x" * (5 * 1024 * 1024))
    assert client.post(
        "/api/v1/candidates/me/resume",
        files={"file": ("large.pdf", too_large, "application/pdf")},
    ).status_code == 413
    docx_buffer = io.BytesIO()
    with zipfile.ZipFile(docx_buffer, "w") as document:
        document.writestr("[Content_Types].xml", "<Types/>")
        document.writestr("word/document.xml", "<document/>")
    docx_upload = client.post(
        "/api/v1/candidates/me/resume",
        files={"file": ("resume.docx", docx_buffer.getvalue(), "application/octet-stream")},
    )
    assert docx_upload.status_code == 201
    assert docx_upload.json()["content_type"].endswith("wordprocessingml.document")
    assert client.delete("/api/v1/candidates/me/resume").status_code == 204
    assert list(tmp_path.iterdir()) == []


def test_candidate_can_attach_resume_to_application_and_authorized_recruiter_can_download(
    client, monkeypatch, tmp_path
):
    from app.core.config import Settings

    monkeypatch.setattr(
        "app.api.v1.candidates.get_settings",
        lambda: Settings(
            jwt_secret_key="test-signing-key-with-at-least-thirty-two-characters",
            owner_bootstrap_enabled=True,
            resume_storage_path=str(tmp_path),
        ),
    )
    monkeypatch.setattr(
        "app.api.v1.recruitment.get_settings",
        lambda: Settings(
            jwt_secret_key="test-signing-key-with-at-least-thirty-two-characters",
            owner_bootstrap_enabled=True,
            resume_storage_path=str(tmp_path),
        ),
    )

    create_recruiter(client)
    assert login(client, "recruiter@example.com", "recruiter-password-123").status_code == 200
    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Python Engineer",
            "company": "Northstar",
            "location": "Bengaluru",
            "employment_type": "Full-time",
            "description": "Build reliable backend services for customers and partners.",
        },
    ).json()
    client.post("/api/v1/auth/logout")

    assert register_candidate(client).status_code == 201
    assert client.post(
        "/api/v1/candidates/me/resume",
        files={"file": ("application-resume.pdf", b"%PDF-1.4\nfirst resume", "application/pdf")},
    ).status_code == 201
    application = client.post(
        "/api/v1/applications",
        json={"job_id": job["id"], "include_resume": True},
    )
    assert application.status_code == 201
    application_id = application.json()["id"]
    assert application.json()["resume_filename"] == "application-resume.pdf"
    original_attachment = client.get(f"/api/v1/applications/{application_id}/resume")
    assert original_attachment.status_code == 200
    assert original_attachment.content == b"%PDF-1.4\nfirst resume"

    client.post("/api/v1/auth/logout")
    create_recruiter(client, "other-recruiter@example.com")
    assert login(client, "other-recruiter@example.com", "recruiter-password-123").status_code == 200
    assert client.get(f"/api/v1/applications/{application_id}/resume").status_code == 404
    client.post("/api/v1/auth/logout")

    assert login(client, "candidate@example.com", "secure-password-123").status_code == 200
    replacement = client.post(
        "/api/v1/candidates/me/resume",
        files={"file": ("replacement.pdf", b"%PDF-1.7\nreplacement resume", "application/pdf")},
    )
    assert replacement.status_code == 201
    assert len(list(tmp_path.iterdir())) == 2
    assert client.get(f"/api/v1/applications/{application_id}/resume").content == b"%PDF-1.4\nfirst resume"

    client.post("/api/v1/auth/logout")
    assert login(client, "recruiter@example.com", "recruiter-password-123").status_code == 200
    recruiter_attachment = client.get(f"/api/v1/applications/{application_id}/resume")
    assert recruiter_attachment.status_code == 200
    assert recruiter_attachment.content == b"%PDF-1.4\nfirst resume"


def test_candidate_and_owner_can_upload_private_profile_photos(client, monkeypatch, tmp_path):
    from app.core.config import Settings

    monkeypatch.setattr(
        "app.api.v1.users.get_settings",
        lambda: Settings(
            jwt_secret_key="test-signing-key-with-at-least-thirty-two-characters",
            owner_bootstrap_enabled=True,
            resume_storage_path=str(tmp_path),
        ),
    )
    assert register_candidate(client).status_code == 201
    upload = client.post(
        "/api/v1/users/me/photo",
        files={"file": ("profile.png", b"\x89PNG\r\n\x1a\nphoto bytes", "image/png")},
    )
    assert upload.status_code == 200
    photo_url = upload.json()["photo_url"]
    assert client.get("/api/v1/auth/me").json()["photo_url"] == photo_url
    assert client.get("/api/v1/candidates/me/profile").json()["photo_url"] == photo_url
    own_photo = client.get(photo_url)
    assert own_photo.status_code == 200
    assert own_photo.content == b"\x89PNG\r\n\x1a\nphoto bytes"
    assert own_photo.headers["cache-control"] == "private, no-store"
    assert own_photo.headers["x-content-type-options"] == "nosniff"

    assert client.post(
        "/api/v1/users/me/photo",
        files={"file": ("profile.png", b"not a png", "image/png")},
    ).status_code == 422
    assert client.post(
        "/api/v1/users/me/photo",
        files={"file": ("profile.svg", b"<svg/>", "image/svg+xml")},
    ).status_code == 415

    client.post("/api/v1/auth/logout")
    create_recruiter(client)
    assert login(client, "recruiter@example.com", "recruiter-password-123").status_code == 200
    assert client.get(photo_url).status_code == 404
    client.post("/api/v1/auth/logout")
    assert login(client, "candidate@example.com", "secure-password-123").status_code == 200
    profile = client.put(
        "/api/v1/candidates/me/profile",
        json={"name": "Casey Candidate", "profile_visible": True},
    )
    assert profile.status_code == 200
    assert profile.json()["photo_url"] == photo_url
    client.post("/api/v1/auth/logout")
    assert login(client, "recruiter@example.com", "recruiter-password-123").status_code == 200
    assert client.get(photo_url).status_code == 200

    client.post("/api/v1/auth/logout")
    create_platform_admin(client)
    assert login(client, "owner@example.com", "owner-password-123").status_code == 200
    owner_upload = client.post(
        "/api/v1/users/me/photo",
        files={"file": ("owner.jpg", b"\xff\xd8\xffowner photo", "image/jpeg")},
    )
    assert owner_upload.status_code == 200
    assert client.get(owner_upload.json()["photo_url"]).content == b"\xff\xd8\xffowner photo"
    assert client.delete("/api/v1/users/me/photo").status_code == 204
    assert client.get(owner_upload.json()["photo_url"]).status_code == 404
