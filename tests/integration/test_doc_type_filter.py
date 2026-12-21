from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService
from copilot.services.search import SEARCH_MODES, SearchService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"
QUESTION = "database pool exhausted"


def prepare(session: Session) -> SearchService:
    IngestionService(session).ingest_corpus(CORPUS)
    provider = FakeEmbeddingProvider()
    IndexingService(session, provider).index_missing()
    return SearchService(session, provider)


@pytest.mark.parametrize("mode", SEARCH_MODES)
def test_the_document_type_filter_keeps_only_that_type(db_session: Session, mode: str) -> None:
    service = prepare(db_session)
    doc_type = service.search(QUESTION, 5, mode="vector")[0].meta["doc_type"]
    hits = service.search(QUESTION, 5, mode=mode, doc_type=doc_type)
    assert hits
    assert all(hit.meta.get("doc_type") == doc_type for hit in hits)


@pytest.mark.parametrize("mode", SEARCH_MODES)
def test_an_unknown_document_type_returns_nothing(db_session: Session, mode: str) -> None:
    service = prepare(db_session)
    assert service.search(QUESTION, 5, mode=mode, doc_type="no-such-type") == []


def test_both_filters_can_be_combined(db_session: Session) -> None:
    service = prepare(db_session)
    first = service.search(QUESTION, 5, mode="vector")[0]
    hits = service.search(
        QUESTION, 5, service=first.meta["service"], doc_type=first.meta["doc_type"]
    )
    assert hits
    assert all(
        hit.meta["service"] == first.meta["service"]
        and hit.meta["doc_type"] == first.meta["doc_type"]
        for hit in hits
    )
