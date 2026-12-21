from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService
from copilot.services.search import SearchService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


def prepare(session: Session) -> SearchService:
    IngestionService(session).ingest_corpus(CORPUS)
    provider = FakeEmbeddingProvider()
    IndexingService(session, provider).index_missing()
    return SearchService(session, provider)


def test_hybrid_returns_at_most_the_limit_sorted_by_score(db_session: Session) -> None:
    hits = prepare(db_session).search("database connection pool exhausted", 7, mode="hybrid")
    scores = [hit.score for hit in hits]
    assert len(hits) == 7
    assert scores == sorted(scores, reverse=True)


def test_hybrid_keeps_a_chunk_that_only_the_keywords_find(db_session: Session) -> None:
    hits = prepare(db_session).search("PAY-5034", 10, mode="hybrid")
    headings = [hit.heading_path for hit in hits]
    assert any(h.endswith("Symptom: PAY-5034 Cardlink timeouts > Diagnosis") for h in headings)


def test_hybrid_respects_the_service_filter(db_session: Session) -> None:
    hits = prepare(db_session).search("key rotation", 5, service="auth-service", mode="hybrid")
    assert len(hits) == 5
    assert {hit.meta["service"] for hit in hits} == {"auth-service"}
