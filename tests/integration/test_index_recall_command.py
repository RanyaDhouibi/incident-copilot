from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from copilot.cli import build_parser, index_recall
from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.services.indexing import IndexingService
from copilot.services.ingestion import IngestionService

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]


def test_the_command_prints_the_measures_and_the_verdict(
    db_session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    IngestionService(db_session).ingest_corpus(ROOT / "data" / "corpus")
    provider = FakeEmbeddingProvider()
    IndexingService(db_session, provider).index_missing()
    questions = ROOT / "data" / "eval" / "questions.yaml"
    args = build_parser().parse_args(["index-recall", "--questions", str(questions)])

    index_recall(db_session, provider, args)

    output = capsys.readouterr().out
    assert "Current embedded chunks:" in output
    assert "A. Mean overlap:" in output
    assert "Predictions right:" in output
    assert "Verdict:" in output
