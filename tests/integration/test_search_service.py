import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session

from copilot.db.models import Chunk, Document, DocumentVersion
from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService
from copilot.services.search import SearchService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"
RUNBOOK = "runbooks/payments-api.md"


def prepare(session: Session) -> SearchService:
    """Ingest the corpus, embed it, and return a search service on top of it."""
    IngestionService(session).ingest_corpus(CORPUS)
    provider = FakeEmbeddingProvider()
    IndexingService(session, provider).index_missing()
    return SearchService(session, provider)


def test_the_best_chunk_for_a_question_is_the_expected_runbook_section(
    db_session: Session,
) -> None:
    question = "payments-api returns 5xx after the last deploy, what should I check?"
    hits = prepare(db_session).search(question, limit=3)
    assert hits[0].source_path == RUNBOOK
    assert hits[0].heading_path.endswith("Symptom: elevated 5xx after a deploy > Diagnosis")


def test_results_are_sorted_from_most_to_least_similar(db_session: Session) -> None:
    hits = prepare(db_session).search("database connection pool exhausted", limit=10)
    scores = [hit.score for hit in hits]
    assert len(hits) == 10
    # The index orders with single precision: equal scores can differ by a rounding error.
    assert all(first >= second - 1e-6 for first, second in zip(scores, scores[1:], strict=False))


def test_the_service_filter_keeps_only_that_service(db_session: Session) -> None:
    hits = prepare(db_session).search("what should I check first?", limit=5, service="auth-service")
    assert len(hits) == 5
    assert {hit.meta["service"] for hit in hits} == {"auth-service"}


def test_old_versions_are_never_returned(db_session: Session, tmp_path: Path) -> None:
    corpus = tmp_path / "corpus"
    shutil.copytree(CORPUS, corpus)
    provider = FakeEmbeddingProvider()
    ingestion = IngestionService(db_session)
    indexing = IndexingService(db_session, provider)
    ingestion.ingest_corpus(corpus)
    indexing.index_missing()  # version 1 of the runbook is embedded
    path = corpus / RUNBOOK
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("up to 50 connections", "up to 20 connections"), encoding="utf-8")
    ingestion.ingest_corpus(corpus)  # version 2 becomes the current one
    indexing.index_missing()

    new_chunks = db_session.execute(
        select(Chunk.id, Chunk.embedding.is_not(None))
        .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .where(
            Document.source_path == RUNBOOK,
            DocumentVersion.is_current.is_(True),
            Chunk.content.contains("up to 20 connections"),
        )
    ).all()
    current_total = db_session.scalar(
        select(func.count(Chunk.id))
        .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
        .where(DocumentVersion.is_current.is_(True), Chunk.embedding.is_not(None))
    )
    assert new_chunks, "version 2 has no current chunk with the new text"
    assert all(embedded for _, embedded in new_chunks), "the new chunk has no embedding"

    # This test is about versions, not about the index. The HNSW index is approximate: in about
    # 7% of the full runs it missed 3 of 119 current chunks. Read exactly, without the index.
    db_session.execute(sql_text("SET LOCAL enable_indexscan = off"))
    hits = SearchService(db_session, provider).search("extra pod open connections", limit=200)

    contents = " ".join(hit.content for hit in hits)
    state = (
        f"new chunk (id, embedded): {new_chunks}; "
        f"current embedded chunks: {current_total}; hits returned: {len(hits)}"
    )
    assert "up to 20 connections" in contents, state
    assert "up to 50 connections" not in contents, state


def test_a_chunk_without_an_embedding_is_never_returned(db_session: Session) -> None:
    IngestionService(db_session).ingest_corpus(CORPUS)
    assert SearchService(db_session, FakeEmbeddingProvider()).search("pool") == []


def test_an_empty_question_is_refused(db_session: Session) -> None:
    with pytest.raises(ValueError, match="empty"):
        SearchService(db_session, FakeEmbeddingProvider()).search("   ")
