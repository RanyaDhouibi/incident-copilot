from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from copilot.api.deps import get_provider
from copilot.db.session import get_db
from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"
URL = "/api/v1/similar-incidents"
QUESTION = "database connection pool exhausted"


@pytest.fixture
def incidents_setup(app: FastAPI, db_session: Session) -> Iterator[None]:
    provider = FakeEmbeddingProvider()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_provider] = lambda: provider
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def indexed(db_session: Session) -> None:
    IngestionService(db_session).ingest_corpus(CORPUS)
    IndexingService(db_session, FakeEmbeddingProvider()).index_missing()


def test_one_postmortem_per_incident(
    client: TestClient, incidents_setup: None, indexed: None
) -> None:
    response = client.post(URL, json={"query": QUESTION, "limit": 4})
    assert response.status_code == 200
    body = response.json()
    assert body["query"] == QUESTION
    incidents = body["incidents"]
    assert 1 <= len(incidents) <= 4
    assert all(item["source_path"].startswith("postmortems/") for item in incidents)
    identifiers = [item["incident_id"] for item in incidents]
    assert None not in identifiers
    assert len(set(identifiers)) == len(identifiers)
    scores = [item["score"] for item in incidents]
    assert scores == sorted(scores, reverse=True)


def test_limit_one_returns_one_incident(
    client: TestClient, incidents_setup: None, indexed: None
) -> None:
    body = client.post(URL, json={"query": QUESTION, "limit": 1}).json()
    assert len(body["incidents"]) == 1


def test_incidents_can_be_limited_to_one_service(
    client: TestClient, incidents_setup: None, indexed: None
) -> None:
    body = client.post(URL, json={"query": QUESTION, "service": "payments-api"}).json()
    assert body["incidents"]
    assert {item["service"] for item in body["incidents"]} == {"payments-api"}


def test_without_any_indexed_chunk_the_list_is_empty(
    client: TestClient, incidents_setup: None
) -> None:
    response = client.post(URL, json={"query": QUESTION})
    assert response.status_code == 200
    assert response.json()["incidents"] == []


@pytest.mark.parametrize(
    "payload",
    [
        {"query": ""},
        {"query": "pool", "limit": 0},
        {"query": "pool", "limit": 11},
        {"query": "x" * 1001},
        {},
    ],
)
def test_invalid_requests_are_rejected_with_422(
    client: TestClient, incidents_setup: None, payload: dict[str, object]
) -> None:
    assert client.post(URL, json=payload).status_code == 422
