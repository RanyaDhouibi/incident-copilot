from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from copilot.api.deps import (
    get_abstention_threshold,
    get_llm_provider,
    get_provider,
    get_reranker_provider,
)
from copilot.db.models import Query as QueryRow
from copilot.db.session import get_db
from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.providers.llm import LLMError, LLMMessage, LLMResponse
from copilot.providers.rerankers import FakeReranker
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"
URL = "/api/v1/answer"
QUESTION = "payments-api returns 5xx after the last deploy, what should I check?"
FAILURE = "the model service rate limit was reached (HTTP 429); try again later"


class BrokenLLM:
    """A model service that is down."""

    name = "broken"

    def complete(self, messages: Sequence[LLMMessage]) -> LLMResponse:
        raise LLMError(FAILURE)


@pytest.fixture
def broken_model(app: FastAPI, db_session: Session) -> Iterator[FastAPI]:
    provider = FakeEmbeddingProvider()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_provider] = lambda: provider
    app.dependency_overrides[get_reranker_provider] = lambda: FakeReranker()
    app.dependency_overrides[get_llm_provider] = lambda: BrokenLLM()
    app.dependency_overrides[get_abstention_threshold] = lambda: -1.0
    yield app
    app.dependency_overrides.clear()


@pytest.fixture
def indexed(db_session: Session) -> None:
    IngestionService(db_session).ingest_corpus(CORPUS)
    IndexingService(db_session, FakeEmbeddingProvider()).index_missing()


def test_a_model_failure_is_a_502_with_a_clear_message(
    client: TestClient, broken_model: FastAPI, indexed: None
) -> None:
    response = client.post(URL, json={"query": QUESTION})
    assert response.status_code == 502
    assert "rate limit" in response.json()["detail"]


def test_a_model_failure_logs_no_answer(
    client: TestClient, broken_model: FastAPI, indexed: None, db_session: Session
) -> None:
    count = select(func.count()).select_from(QueryRow)
    before = db_session.scalar(count)
    assert client.post(URL, json={"query": QUESTION}).status_code == 502
    assert db_session.scalar(count) == before


def test_weak_evidence_still_abstains_when_the_model_is_down(
    client: TestClient, broken_model: FastAPI, indexed: None
) -> None:
    broken_model.dependency_overrides[get_abstention_threshold] = lambda: 5.0
    response = client.post(URL, json={"query": QUESTION})
    assert response.status_code == 200
    assert response.json()["reason"] == "weak_evidence"
