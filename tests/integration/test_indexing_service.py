import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from copilot.db.models import Chunk
from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"
RUNBOOK = "runbooks/payments-api.md"


def count_chunks(session: Session, with_embedding: bool | None = None) -> int:
    statement = select(func.count()).select_from(Chunk)
    if with_embedding is True:
        statement = statement.where(Chunk.embedding.is_not(None))
    elif with_embedding is False:
        statement = statement.where(Chunk.embedding.is_(None))
    return session.scalar(statement) or 0


def test_every_chunk_gets_an_embedding(db_session: Session) -> None:
    IngestionService(db_session).ingest_corpus(CORPUS)
    service = IndexingService(db_session, FakeEmbeddingProvider(), batch_size=10)

    assert service.index_missing() == 119

    assert count_chunks(db_session, with_embedding=False) == 0
    assert count_chunks(db_session, with_embedding=True) == 119


def test_a_second_run_has_nothing_to_do(db_session: Session) -> None:
    IngestionService(db_session).ingest_corpus(CORPUS)
    service = IndexingService(db_session, FakeEmbeddingProvider())
    service.index_missing()
    assert service.index_missing() == 0


def test_the_model_name_is_recorded_on_each_chunk(db_session: Session) -> None:
    IngestionService(db_session).ingest_corpus(CORPUS)
    IndexingService(db_session, FakeEmbeddingProvider()).index_missing()
    statement = (
        select(func.count())
        .select_from(Chunk)
        .where(Chunk.meta.contains({"embedding_model": "fake-hash-384"}))
    )
    assert db_session.scalar(statement) == 119


def test_old_versions_are_not_indexed(db_session: Session, tmp_path: Path) -> None:
    corpus = tmp_path / "corpus"
    shutil.copytree(CORPUS, corpus)
    ingestion = IngestionService(db_session)
    ingestion.ingest_corpus(corpus)
    path = corpus / RUNBOOK
    path.write_text(path.read_text(encoding="utf-8") + "\n## Notes\nNew note.\n", encoding="utf-8")
    ingestion.ingest_corpus(corpus)

    embedded = IndexingService(db_session, FakeEmbeddingProvider()).index_missing()

    assert embedded == 119 - 9 + 10
    assert count_chunks(db_session) == 119 + 10
    assert count_chunks(db_session, with_embedding=True) == 120


def test_a_provider_with_the_wrong_dimension_is_refused(db_session: Session) -> None:
    service = IndexingService(db_session, FakeEmbeddingProvider(dimension=8))
    with pytest.raises(ValueError, match="384"):
        service.index_missing()
