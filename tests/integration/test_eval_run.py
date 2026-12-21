from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from copilot.evaluation.dataset import load_questions
from copilot.evaluation.report import overall_summary
from copilot.evaluation.runner import run_evaluation
from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService
from copilot.services.search import SearchService

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]


def test_the_full_evaluation_runs_on_the_real_corpus_and_questions(db_session: Session) -> None:
    IngestionService(db_session).ingest_corpus(ROOT / "data" / "corpus")
    provider = FakeEmbeddingProvider()
    IndexingService(db_session, provider).index_missing()
    service = SearchService(db_session, provider)
    questions = load_questions(ROOT / "data" / "eval" / "questions.yaml")

    report = run_evaluation(lambda text, limit: service.search(text, limit), questions, k=5)

    summary = overall_summary(report)
    assert summary.questions == 38
    assert 0.0 <= summary.recall <= 1.0
    assert len(report.results) == 42
