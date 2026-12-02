from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from copilot.db.session import get_db


class FakeSession:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def execute(self, *args, **kwargs):
        if self.fail:
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))


def test_liveness_does_not_need_database(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_ok(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[get_db] = lambda: FakeSession()
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json()["database"] == "up"


def test_readiness_returns_503_when_db_down(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[get_db] = lambda: FakeSession(fail=True)
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
