import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from copilot.cli import ingest
from copilot.db.models import Chunk, Document
from copilot.rag.ingestion.parsing import ParseError

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


def count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_ingest_stores_the_whole_corpus(db_session: Session) -> None:
    report = ingest(db_session, CORPUS)
    assert report.count("new") == 14
    assert count(db_session, Chunk) == 119


def test_ingest_keeps_nothing_when_a_file_is_invalid(db_session: Session, tmp_path: Path) -> None:
    broken = tmp_path / "corpus"
    shutil.copytree(CORPUS, broken)
    (broken / "runbooks" / "payments-api.md").write_text("# no front matter\n", encoding="utf-8")

    with pytest.raises(ParseError):
        ingest(db_session, broken)

    assert count(db_session, Document) == 0
    assert count(db_session, Chunk) == 0
