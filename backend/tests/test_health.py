from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.main import app


def test_liveness_reports_api_process_is_up() -> None:
    response = TestClient(app).get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_root_reports_application_name() -> None:
    response = TestClient(app).get("/")

    assert response.status_code == 200
    assert response.json()["name"] == "HireSphere AI"


def test_readiness_returns_service_unavailable_when_database_fails(
    monkeypatch,
) -> None:
    class UnavailableDatabase:
        def connect(self):
            raise SQLAlchemyError("database connection failed")

    monkeypatch.setattr("app.api.v1.health.engine", UnavailableDatabase())

    response = TestClient(app).get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database is unavailable"}
