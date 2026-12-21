from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db.models import Chunk
from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.rag.embedding_text import embedding_text
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


def test_rebuild_computes_every_embedding_again(db_session: Session) -> None:
    IngestionService(db_session).ingest_corpus(CORPUS)
    service = IndexingService(db_session, FakeEmbeddingProvider())
    first = service.index_missing()
    assert first > 100
    assert service.index_missing() == 0
    assert service.rebuild() == first


def test_the_embedded_text_includes_the_service_and_the_document_type(
    db_session: Session,
) -> None:
    IngestionService(db_session).ingest_corpus(CORPUS)
    provider = FakeEmbeddingProvider()
    IndexingService(db_session, provider).index_missing()

    chunk = db_session.scalars(select(Chunk).order_by(Chunk.id).limit(1)).one()
    text = embedding_text(chunk.heading_path, chunk.content, chunk.meta)
    expected = provider.embed_documents([text])[0]

    assert text.startswith(f"{chunk.meta['service']} {chunk.meta['doc_type']}\n")
    assert [float(value) for value in chunk.embedding] == pytest.approx(expected, abs=1e-5)
