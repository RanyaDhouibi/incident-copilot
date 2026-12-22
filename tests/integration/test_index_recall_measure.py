from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from copilot.evaluation.dataset import EvalQuestion
from copilot.evaluation.index_recall import measure_index_recall
from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


def prepare(session: Session) -> FakeEmbeddingProvider:
    IngestionService(session).ingest_corpus(CORPUS)
    provider = FakeEmbeddingProvider()
    IndexingService(session, provider).index_missing()
    return provider


def test_the_measure_runs_and_the_exact_read_is_complete(db_session: Session) -> None:
    # The exact read is checked inside the measure, which raises if it is not complete.
    # The completeness of the index search is not asserted: it is what is being measured.
    provider = prepare(db_session)
    questions = [
        EvalQuestion(id="t1", category="symptom", question="payments-api returns 5xx"),
        EvalQuestion(id="t2", category="alert", question="database pool above 90 percent"),
    ]

    report = measure_index_recall(db_session, provider, questions)

    assert report.total_chunks > 0
    assert len(report.results) == 2
    assert all(0.0 <= item.overlap <= 1.0 for item in report.results)
    assert all(item.returned <= report.total_chunks for item in report.results)


def test_no_question_is_refused(db_session: Session) -> None:
    with pytest.raises(ValueError, match="no question"):
        measure_index_recall(db_session, FakeEmbeddingProvider(), [])
