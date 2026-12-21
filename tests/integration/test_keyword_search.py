import shutil
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.services.ingestion import IngestionService
from copilot.services.search import SearchService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"
RUNBOOK = "runbooks/payments-api.md"


def keyword_service(session: Session) -> SearchService:
    """A search service on an ingested corpus that was never embedded."""
    IngestionService(session).ingest_corpus(CORPUS)
    return SearchService(session, FakeEmbeddingProvider())


def test_an_error_code_written_in_a_title_is_found(db_session: Session) -> None:
    hits = keyword_service(db_session).search("PAY-5034", limit=20, mode="keyword")
    headings = [hit.heading_path for hit in hits]
    assert any(h.endswith("Symptom: PAY-5034 Cardlink timeouts > Diagnosis") for h in headings)
    assert not any("PAY-5021" in hit.content and "PAY-5034" not in hit.content for hit in hits)


def test_keyword_search_does_not_need_any_embedding(db_session: Session) -> None:
    assert keyword_service(db_session).search("pool", mode="keyword")


def test_the_service_filter_keeps_only_that_service(db_session: Session) -> None:
    hits = keyword_service(db_session).search(
        "key rotation", limit=5, service="auth-service", mode="keyword"
    )
    assert hits
    assert {hit.meta["service"] for hit in hits} == {"auth-service"}


def test_a_question_without_any_word_returns_nothing(db_session: Session) -> None:
    assert keyword_service(db_session).search("?!", mode="keyword") == []


def test_an_unknown_mode_is_refused(db_session: Session) -> None:
    with pytest.raises(ValueError, match="mode"):
        keyword_service(db_session).search("pool", mode="magic")


def test_old_versions_are_never_returned(db_session: Session, tmp_path: Path) -> None:
    corpus = tmp_path / "corpus"
    shutil.copytree(CORPUS, corpus)
    ingestion = IngestionService(db_session)
    ingestion.ingest_corpus(corpus)
    path = corpus / RUNBOOK
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("up to 50 connections", "up to 20 connections"), encoding="utf-8")
    ingestion.ingest_corpus(corpus)

    service = SearchService(db_session, FakeEmbeddingProvider())
    hits = service.search("extra pod open connections", limit=200, mode="keyword")

    contents = " ".join(hit.content for hit in hits)
    assert "up to 20 connections" in contents
    assert "up to 50 connections" not in contents
