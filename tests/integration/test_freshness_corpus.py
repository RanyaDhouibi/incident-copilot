from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.repositories.chunks import ChunkRepository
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


def test_the_releases_come_from_the_changelog(db_session: Session) -> None:
    prepare(db_session)
    releases = ChunkRepository(db_session).list_releases()
    assert len(releases) == 14
    assert releases == sorted(releases, key=lambda r: (r.release_date, r.service, r.version))


@pytest.mark.parametrize("service_name", ["payments-api", "search-service", "notification-service"])
def test_the_stale_runbooks_of_the_corpus_get_a_warning(
    db_session: Session, service_name: str
) -> None:
    service = prepare(db_session)
    hits = service.search("what should I check", 5, service=service_name, doc_type="runbook")
    assert hits
    assert all(hit.warning for hit in hits)


@pytest.mark.parametrize("service_name", ["orders-api", "payments-worker"])
def test_the_other_runbooks_overtaken_by_the_changelog_get_a_warning(
    db_session: Session, service_name: str
) -> None:
    service = prepare(db_session)
    hits = service.search("what should I check", 5, service=service_name, doc_type="runbook")
    assert hits
    assert all(hit.warning for hit in hits)


def test_an_up_to_date_runbook_has_no_warning(db_session: Session) -> None:
    service = prepare(db_session)
    hits = service.search("what should I check", 5, service="auth-service", doc_type="runbook")
    assert hits
    assert all(hit.warning is None for hit in hits)
