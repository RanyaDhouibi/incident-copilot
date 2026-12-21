from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService
from copilot.services.search import SEARCH_MODES, SearchService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


def prepare(session: Session) -> SearchService:
    IngestionService(session).ingest_corpus(CORPUS)
    provider = FakeEmbeddingProvider()
    IndexingService(session, provider).index_missing()
    return SearchService(session, provider)


@pytest.mark.parametrize("mode", SEARCH_MODES)
def test_a_cap_of_one_never_returns_two_chunks_of_a_document(
    db_session: Session, mode: str
) -> None:
    hits = prepare(db_session).search("database pool exhausted", 5, mode=mode, max_per_document=1)
    assert hits
    assert len({hit.source_path for hit in hits}) == len(hits)


def test_a_huge_cap_gives_the_same_ranking_as_no_cap(db_session: Session) -> None:
    service = prepare(db_session)
    plain = service.search("database pool exhausted", 5, mode="codes")
    capped = service.search("database pool exhausted", 5, mode="codes", max_per_document=100)
    assert [hit.chunk_id for hit in capped] == [hit.chunk_id for hit in plain]
