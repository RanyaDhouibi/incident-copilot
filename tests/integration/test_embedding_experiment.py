from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db.models import Chunk
from copilot.evaluation.dataset import load_questions
from copilot.evaluation.experiment import VARIANTS, compare_variants, reembed_current_chunks
from copilot.evaluation.report import format_comparison
from copilot.providers.embeddings import EmbeddingProvider, FakeEmbeddingProvider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]


def prepare(session: Session) -> EmbeddingProvider:
    IngestionService(session).ingest_corpus(ROOT / "data" / "corpus")
    provider = FakeEmbeddingProvider()
    IndexingService(session, provider).index_missing()
    return provider


def first_embedding(session: Session) -> list[float]:
    session.expire_all()
    statement = select(Chunk).where(Chunk.embedding.is_not(None)).order_by(Chunk.id).limit(1)
    chunk = session.scalars(statement).one()
    return [float(value) for value in chunk.embedding]


def test_reembedding_replaces_the_stored_vectors(db_session: Session) -> None:
    provider = prepare(db_session)
    before = first_embedding(db_session)
    count = reembed_current_chunks(db_session, provider, VARIANTS["content_only"])
    assert count > 100
    assert first_embedding(db_session) != before


def test_the_experiment_leaves_the_stored_vectors_untouched(db_session: Session) -> None:
    provider = prepare(db_session)
    before = first_embedding(db_session)
    questions = load_questions(ROOT / "data" / "eval" / "questions.yaml")

    reports = compare_variants(db_session, provider, questions, k=5)

    assert list(reports) == list(VARIANTS)
    assert first_embedding(db_session) == before
    text = format_comparison(reports)
    for name in VARIANTS:
        assert name in text
