import shutil
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from copilot.db.models import Chunk, Document, DocumentVersion, Service
from copilot.rag.ingestion.parsing import ParseError
from copilot.services.ingestion import IngestionService

pytestmark = pytest.mark.integration

CORPUS = Path(__file__).resolve().parents[2] / "data" / "corpus"
RUNBOOK = "runbooks/payments-api.md"
NEW_SECTION = "\n## Notes\nNew note.\n"


def count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def current_chunks(session: Session, source_path: str) -> list[Chunk]:
    """The chunks of the current version of a document: what a search will use."""
    statement = (
        select(Chunk)
        .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .where(Document.source_path == source_path, DocumentVersion.is_current.is_(True))
        .order_by(Chunk.position)
    )
    return list(session.scalars(statement))


@pytest.fixture
def corpus(tmp_path: Path) -> Path:
    """A private copy of the corpus that a test is free to modify."""
    target = tmp_path / "corpus"
    shutil.copytree(CORPUS, target)
    return target


def test_the_first_ingestion_stores_the_whole_corpus(db_session: Session, corpus: Path) -> None:
    report = IngestionService(db_session).ingest_corpus(corpus)
    assert len(report.outcomes) == 14
    assert report.count("new") == 14
    assert count(db_session, Service) == 7
    assert count(db_session, Document) == 14
    assert count(db_session, DocumentVersion) == 14
    assert count(db_session, Chunk) == 119


def test_a_second_ingestion_changes_nothing(db_session: Session, corpus: Path) -> None:
    service = IngestionService(db_session)
    service.ingest_corpus(corpus)
    report = service.ingest_corpus(corpus)
    assert report.count("unchanged") == 14
    assert count(db_session, DocumentVersion) == 14
    assert count(db_session, Chunk) == 119


def test_a_modified_file_becomes_a_new_current_version(db_session: Session, corpus: Path) -> None:
    service = IngestionService(db_session)
    service.ingest_corpus(corpus)
    path = corpus / RUNBOOK
    path.write_text(path.read_text(encoding="utf-8") + NEW_SECTION, encoding="utf-8")

    report = service.ingest_corpus(corpus)

    assert report.outcomes[RUNBOOK] == "updated"
    assert report.count("unchanged") == 13
    assert count(db_session, DocumentVersion) == 15
    assert count(db_session, Chunk) == 119 + 10
    assert len(current_chunks(db_session, RUNBOOK)) == 10


def test_going_back_to_the_previous_content_restores_that_version(
    db_session: Session, corpus: Path
) -> None:
    service = IngestionService(db_session)
    service.ingest_corpus(corpus)
    path = corpus / RUNBOOK
    original = path.read_text(encoding="utf-8")
    path.write_text(original + NEW_SECTION, encoding="utf-8")
    service.ingest_corpus(corpus)
    path.write_text(original, encoding="utf-8")

    report = service.ingest_corpus(corpus)

    assert report.outcomes[RUNBOOK] == "restored"
    assert count(db_session, DocumentVersion) == 15
    assert count(db_session, Chunk) == 119 + 10
    assert len(current_chunks(db_session, RUNBOOK)) == 9


def test_chunks_can_be_filtered_by_service_in_the_database(
    db_session: Session, corpus: Path
) -> None:
    IngestionService(db_session).ingest_corpus(corpus)
    statement = (
        select(func.count())
        .select_from(Chunk)
        .where(Chunk.meta.contains({"service": "payments-api"}))
    )
    assert db_session.scalar(statement) == 21


def test_chunks_can_be_found_by_error_code_in_the_database(
    db_session: Session, corpus: Path
) -> None:
    IngestionService(db_session).ingest_corpus(corpus)
    statement = (
        select(func.count())
        .select_from(Chunk)
        .where(Chunk.meta.contains({"error_codes": ["PAY-5021"]}))
    )
    assert db_session.scalar(statement) == 7


def test_an_invalid_file_stops_the_run_and_nothing_is_kept(
    db_session: Session, corpus: Path
) -> None:
    (corpus / RUNBOOK).write_text("# no front matter\n", encoding="utf-8")

    with pytest.raises(ParseError, match=r"payments-api\.md"):
        IngestionService(db_session).ingest_corpus(corpus)
    db_session.rollback()

    assert count(db_session, Document) == 0
    assert count(db_session, Chunk) == 0


def test_a_service_missing_from_the_registry_is_rejected(db_session: Session, corpus: Path) -> None:
    registry = corpus / "services.yaml"
    text = registry.read_text(encoding="utf-8")
    registry.write_text(text.replace("name: payments-api", "name: payments-gateway"))

    with pytest.raises(ParseError, match="not in the registry"):
        IngestionService(db_session).ingest_corpus(corpus)
