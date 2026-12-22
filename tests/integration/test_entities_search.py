from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService
from copilot.services.search import SearchService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"
QUESTIONS_WITHOUT_SERVICE = [
    "what should I check first?",
    "What is PAY-5034?",
    "the payments queue is backed up",
    "database connection pool exhausted",
]


def prepare(session: Session) -> SearchService:
    IngestionService(session).ingest_corpus(CORPUS)
    provider = FakeEmbeddingProvider()
    IndexingService(session, provider).index_missing()
    return SearchService(session, provider)


def test_without_a_named_service_entities_gives_exactly_the_codes_results(
    db_session: Session,
) -> None:
    service = prepare(db_session)
    for question in QUESTIONS_WITHOUT_SERVICE:
        codes = service.search(question, 5, mode="codes")
        entities = service.search(question, 5, mode="entities")
        assert [(h.chunk_id, h.score) for h in entities] == [(h.chunk_id, h.score) for h in codes]


def test_a_question_naming_a_service_runs_on_the_real_database(db_session: Session) -> None:
    hits = prepare(db_session).search("Why does payments-api return 5xx?", 5, mode="entities")
    assert len(hits) == 5
