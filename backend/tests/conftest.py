import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Application, Job, User  # noqa: F401
from app.db.base import Base
from app.db.dependencies import get_db
from app.main import app
from app.core.config import Settings


@pytest.fixture
def client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    def override_get_db():
        with testing_session() as session:
            yield session

    monkeypatch.setattr(
        "app.api.v1.auth.get_settings",
        lambda: Settings(
            jwt_secret_key="test-signing-key-with-at-least-thirty-two-characters",
            owner_bootstrap_enabled=True,
        ),
    )
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()
