from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db.models import Chunk, Document, DocumentVersion
from copilot.evaluation.dataset import load_questions
from copilot.services.ingestion import IngestionService

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]


def test_every_expected_chunk_exists_in_the_corpus(db_session: Session) -> None:
    IngestionService(db_session).ingest_corpus(ROOT / "data" / "corpus")
    statement = (
        select(Document.source_path, Chunk.heading_path)
        .join(DocumentVersion, DocumentVersion.document_id == Document.id)
        .join(Chunk, Chunk.version_id == DocumentVersion.id)
        .where(DocumentVersion.is_current.is_(True))
    )
    chunks = [(source, heading) for source, heading in db_session.execute(statement)]

    missing = []
    for question in load_questions(ROOT / "data" / "eval" / "questions.yaml"):
        for expected in question.expected:
            if not any(expected.matches(source, heading) for source, heading in chunks):
                missing.append(f"{question.id}: {expected.source} | {expected.section}")
    assert not missing, "expected chunks not found:\n" + "\n".join(missing)
