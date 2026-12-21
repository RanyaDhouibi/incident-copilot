from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService
from copilot.services.search import SearchService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"
QUESTIONS_WITHOUT_CODE = [
    "what should I check first?",
    "the payments queue is backed up",
    "database connection pool exhausted",
    "users cannot log in after a key rotation",
]


def prepare(session: Session) -> SearchService:
    IngestionService(session).ingest_corpus(CORPUS)
    provider = FakeEmbeddingProvider()
    IndexingService(session, provider).index_missing()
    return SearchService(session, provider)


def test_a_question_without_a_code_gives_exactly_the_vector_results(db_session: Session) -> None:
    service = prepare(db_session)
    for question in QUESTIONS_WITHOUT_CODE:
        plain = service.search(question, 5, mode="vector")
        boosted = service.search(question, 5, mode="codes")
        assert [(h.chunk_id, h.score) for h in boosted] == [(h.chunk_id, h.score) for h in plain]


def test_a_question_with_a_code_runs_on_the_real_database(db_session: Session) -> None:
    hits = prepare(db_session).search("What is PAY-5034?", 5, mode="codes")
    assert len(hits) == 5
    assert all(-1.0 <= hit.score <= 1.0 for hit in hits)
