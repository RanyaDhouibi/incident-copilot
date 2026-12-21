from pathlib import Path

import pytest
from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from copilot.db.models import Chunk
from copilot.services.ingestion import IngestionService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"


def paths_matching(session: Session, quoted_term: str) -> list[str]:
    statement = select(Chunk.heading_path).where(
        Chunk.tsv.op("@@")(func.to_tsquery(literal_column("'english'"), quoted_term))
    )
    return list(session.scalars(statement))


def test_a_code_written_only_in_a_section_title_is_found_by_keywords(
    db_session: Session,
) -> None:
    IngestionService(db_session).ingest_corpus(CORPUS)
    paths = paths_matching(db_session, "'PAY-5034'")
    assert any(path.endswith("Symptom: PAY-5034 Cardlink timeouts > Diagnosis") for path in paths)


def test_another_code_does_not_match(db_session: Session) -> None:
    IngestionService(db_session).ingest_corpus(CORPUS)
    paths = paths_matching(db_session, "'PAY-5034'")
    assert not any("PAY-5021" in path for path in paths)
