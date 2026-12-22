import re
from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from copilot.db.session import get_db
from copilot.repositories.api_keys import ApiKeyRepository
from copilot.services.api_keys import hash_key

pytestmark = pytest.mark.integration

HEADER = "X-API-Key"
USAGE = "/api/v1/usage"
FEEDBACK = "/api/v1/answers/2000000/feedback"  # no such answer: 404 once the key is accepted
# The only routes that need no key. Any other route must refuse a request without one.
PUBLIC_PATHS = {
    "/api/v1/health",
    "/api/v1/health/ready",
    "/openapi.json",
    "/docs",
    "/docs/oauth2-redirect",
    "/redoc",
}


@pytest.fixture
def anonymous_client(app: FastAPI, db_session: Session) -> Iterator[TestClient]:
    """A client that sends no key. It uses the database of the test."""
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def scan_routes(app: FastAPI, client: TestClient) -> tuple[int, list[str]]:
    """Call every route without a key. Return how many were called and which ones answered.

    The routes come from the OpenAPI schema: FastAPI keeps the included routers as such in
    `app.routes`. A route hidden from the schema would not be checked.
    """
    checked = 0
    unprotected = []
    for path, operations in app.openapi()["paths"].items():
        if path in PUBLIC_PATHS:
            continue
        concrete_path = re.sub(r"\{[^}]+\}", "1", path)
        for method in operations:
            if method.upper() not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                continue
            checked += 1
            if client.request(method.upper(), concrete_path).status_code != 401:
                unprotected.append(f"{method.upper()} {path}")
    return checked, unprotected


def test_no_route_is_left_unprotected(app: FastAPI, anonymous_client: TestClient) -> None:
    checked, unprotected = scan_routes(app, anonymous_client)

    assert checked >= 5  # guard: the scan must really have looked at the routes
    assert unprotected == []


def test_the_scan_catches_a_route_added_without_protection(
    app: FastAPI, anonymous_client: TestClient
) -> None:
    @app.get("/api/v1/forgotten")
    def forgotten() -> dict[str, str]:
        return {"secret": "data"}

    _, unprotected = scan_routes(app, anonymous_client)

    assert unprotected == ["GET /api/v1/forgotten"]


def test_public_routes_need_no_key(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/api/v1/health").status_code == 200
    assert anonymous_client.get("/api/v1/health/ready").status_code == 200


def test_unknown_key_is_refused(anonymous_client: TestClient) -> None:
    response = anonymous_client.get(USAGE, headers={HEADER: "icp_unknown"})

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "ApiKey"


def test_empty_key_is_refused(anonymous_client: TestClient) -> None:
    assert anonymous_client.get(USAGE, headers={HEADER: ""}).status_code == 401


def test_revoked_key_is_refused_with_the_same_answer_as_an_unknown_one(
    anonymous_client: TestClient, db_session: Session, make_api_key: Callable[[str], str]
) -> None:
    repository = ApiKeyRepository(db_session)
    key = make_api_key("admin")
    stored = repository.find_active(hash_key(key))
    assert stored is not None
    repository.revoke(stored.id)

    revoked = anonymous_client.get(USAGE, headers={HEADER: key})
    unknown = anonymous_client.get(USAGE, headers={HEADER: "icp_unknown"})

    assert revoked.status_code == 401
    assert revoked.json() == unknown.json()


def test_reader_key_cannot_read_the_usage(
    anonymous_client: TestClient, make_api_key: Callable[[str], str]
) -> None:
    response = anonymous_client.get(USAGE, headers={HEADER: make_api_key("reader")})

    assert response.status_code == 403


@pytest.mark.parametrize("role", ["reader", "admin"])
def test_both_roles_pass_on_a_reader_route(
    anonymous_client: TestClient, make_api_key: Callable[[str], str], role: str
) -> None:
    headers = {HEADER: make_api_key(role)}

    response = anonymous_client.post(FEEDBACK, json={"rating": 1}, headers=headers)

    assert response.status_code == 404  # the key was accepted, the answer does not exist


def test_admin_key_can_read_the_usage(
    anonymous_client: TestClient, make_api_key: Callable[[str], str]
) -> None:
    response = anonymous_client.get(USAGE, headers={HEADER: make_api_key("admin")})

    assert response.status_code == 200
