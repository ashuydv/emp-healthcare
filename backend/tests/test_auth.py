from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import app

settings = get_settings()


def _unauthenticated_client():
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


class TestTokenIssuance:
    def test_issues_token_for_valid_demo_credentials(self):
        client = next(_unauthenticated_client())

        response = client.post(
            "/auth/token", json={"client_id": settings.smart_client_id, "client_secret": "demo-secret"}
        )

        assert response.status_code == 200
        body = response.json()
        assert body["token_type"] == "bearer"
        assert body["access_token"]

    def test_rejects_invalid_client_secret(self):
        client = next(_unauthenticated_client())

        response = client.post(
            "/auth/token", json={"client_id": settings.smart_client_id, "client_secret": "wrong"}
        )

        assert response.status_code == 401


class TestProtectedRouteWithoutToken:
    def test_rejects_request_with_no_bearer_token(self):
        client = next(_unauthenticated_client())

        response = client.get("/patients")

        assert response.status_code == 401

    def test_accepts_request_with_valid_issued_token(self):
        client = next(_unauthenticated_client())

        token_response = client.post(
            "/auth/token", json={"client_id": settings.smart_client_id, "client_secret": "demo-secret"}
        )
        access_token = token_response.json()["access_token"]

        response = client.get("/patients", headers={"Authorization": f"Bearer {access_token}"})

        assert response.status_code == 200
