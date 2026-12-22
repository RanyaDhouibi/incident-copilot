from collections.abc import Callable, Iterator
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
URL = "/api/v1/search"


@pytest.fixture
def search_client(
    app: FastAPI, db_session: Session, make_api_key: Callable[[str], str]
) -> Iterator[TestClient]:
    provider = FakeEmbeddingProvider()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_provider] = lambda: provider
    with TestClient(app, headers={"X-API-Key": make_api_key("reader")}) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def indexed(db_session: Session) -> None:
    IngestionService(db_session).ingest_corpus(CORPUS)
    IndexingService(db_session, FakeEmbeddingProvider()).index_missing()


def test_search_returns_ranked_results_with_their_source(
    search_client: TestClient, indexed: None
) -> None:
    question = "payments-api returns 5xx after the last deploy, what should I check?"
    response = search_client.post(URL, json={"query": question, "limit": 3})
    assert response.status_code == 200
    body = response.json()
    assert body["query"] == question
    results = body["results"]
    assert len(results) == 3
    assert results[0]["source_path"] == "runbooks/payments-api.md"
    assert results[0]["service"] == "payments-api"
    assert results[0]["doc_type"] == "runbook"
    scores = [item["score"] for item in results]
    assert scores == sorted(scores, reverse=True)


def test_search_can_be_limited_to_one_service(search_client: TestClient, indexed: None) -> None:
    response = search_client.post(
        URL, json={"query": "what should I check first?", "service": "auth-service"}
    )
    assert response.status_code == 200
    services = {item["service"] for item in response.json()["results"]}
    assert services == {"auth-service"}


def test_search_without_any_indexed_chunk_returns_an_empty_list(
    search_client: TestClient,
) -> None:
    response = search_client.post(URL, json={"query": "connection pool"})
    assert response.status_code == 200
    assert response.json()["results"] == []


@pytest.mark.parametrize(
    "payload",
    [
        {"query": ""},
        {"query": "   "},
        {"query": "pool", "limit": 0},
        {"query": "pool", "limit": 500},
        {},
    ],
)
def test_invalid_requests_are_rejected_with_422(
    search_client: TestClient, payload: dict[str, object]
) -> None:
    assert search_client.post(URL, json=payload).status_code == 422
