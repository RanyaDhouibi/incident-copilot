from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from copilot.api.deps import (
    get_abstention_threshold,
    get_llm_provider,
    get_provider,
    get_reranker_provider,
)
from copilot.db.session import get_db
from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.providers.llm import MockLLM
from copilot.providers.rerankers import FakeReranker
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"
URL = "/api/v1/answer"
QUESTION = "payments-api returns 5xx after the last deploy, what should I check?"

Setup = Callable[..., MockLLM]


@pytest.fixture
def answer_setup(app: FastAPI, db_session: Session) -> Iterator[Setup]:
    provider = FakeEmbeddingProvider()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_provider] = lambda: provider
    app.dependency_overrides[get_reranker_provider] = lambda: FakeReranker()

    def setup(replies: tuple[str, ...] = ("Mock answer.",), threshold: float = -1.0) -> MockLLM:
        llm = MockLLM(replies)
        app.dependency_overrides[get_llm_provider] = lambda: llm
        app.dependency_overrides[get_abstention_threshold] = lambda: threshold
        return llm

    yield setup
    app.dependency_overrides.clear()


@pytest.fixture
def indexed(db_session: Session) -> None:
    IngestionService(db_session).ingest_corpus(CORPUS)
    IndexingService(db_session, FakeEmbeddingProvider()).index_missing()


def test_cited_answer_is_verified(client: TestClient, answer_setup: Setup, indexed: None) -> None:
    reply = "Check the payments-api pods first [1]."
    answer_setup((reply,))
    response = client.post(URL, json={"query": QUESTION, "limit": 3})
    assert response.status_code == 200
    body = response.json()
    assert body["query"] == QUESTION
    assert body["text"] == reply
    assert body["abstained"] is False
    assert body["verified"] is True
    assert body["model"] == "mock"
    assert body["citations"]["cited"] == [1]
    assert [source["number"] for source in body["sources"]] == [1, 2, 3]
    assert body["usage"]["prompt_tokens"] > 0


def test_weak_evidence_abstains_without_calling_the_model(
    client: TestClient, answer_setup: Setup, indexed: None
) -> None:
    llm = answer_setup(threshold=5.0)
    body = client.post(URL, json={"query": QUESTION}).json()
    assert body["abstained"] is True
    assert body["reason"] == "weak_evidence"
    assert body["verified"] is True
    assert "not contain enough evidence" in body["text"]
    assert body["citations"] is None
    assert body["usage"] == {"prompt_tokens": 0, "completion_tokens": 0}
    assert len(body["sources"]) == 5
    assert llm.calls == []


def test_model_can_abstain(client: TestClient, answer_setup: Setup, indexed: None) -> None:
    answer_setup(("NO_ANSWER",))
    body = client.post(URL, json={"query": QUESTION}).json()
    assert body["abstained"] is True
    assert body["reason"] == "model"


def test_invalid_citation_is_reported_not_hidden(
    client: TestClient, answer_setup: Setup, indexed: None
) -> None:
    answer_setup(("Restart the pods [9].",))
    body = client.post(URL, json={"query": QUESTION}).json()
    assert body["text"] == "Restart the pods [9]."
    assert body["abstained"] is False
    assert body["verified"] is False
    assert body["citations"]["invalid"] == [9]


def test_without_any_indexed_chunk_it_abstains(client: TestClient, answer_setup: Setup) -> None:
    answer_setup()
    body = client.post(URL, json={"query": "connection pool"}).json()
    assert body["abstained"] is True
    assert body["reason"] == "weak_evidence"
    assert body["best_score"] is None
    assert body["sources"] == []


def test_answer_can_be_limited_to_one_service(
    client: TestClient, answer_setup: Setup, indexed: None
) -> None:
    answer_setup(("Check the auth keys first [1].",))
    body = client.post(URL, json={"query": "what should I check first?", "service": "auth-service"})
    services = {source["service"] for source in body.json()["sources"]}
    assert services == {"auth-service"}


def test_stale_runbook_warning_is_returned_with_the_sources(
    client: TestClient, answer_setup: Setup, indexed: None
) -> None:
    answer_setup()
    payload = {"query": QUESTION, "service": "payments-api", "doc_type": "runbook"}
    sources = client.post(URL, json=payload).json()["sources"]
    assert any(source["warning"] for source in sources)


@pytest.mark.parametrize(
    "payload",
    [
        {"query": ""},
        {"query": "   "},
        {"query": "pool", "limit": 0},
        {"query": "pool", "limit": 11},
        {},
    ],
)
def test_invalid_requests_are_rejected_with_422(
    client: TestClient, answer_setup: Setup, payload: dict[str, object]
) -> None:
    answer_setup()
    assert client.post(URL, json=payload).status_code == 422
