import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from copilot.db.models import Chunk, DocumentVersion
from copilot.repositories.chunks import ChunkRepository, NewChunk
from copilot.repositories.documents import DocumentRepository
from copilot.repositories.services import ServiceRepository

pytestmark = pytest.mark.integration

HASH_A = "a" * 64
HASH_B = "b" * 64
PATH = "runbooks/payments-api.md"


def test_service_get_or_create_is_idempotent(db_session: Session) -> None:
    repo = ServiceRepository(db_session)
    first = repo.get_or_create("payments-api", "payments")
    second = repo.get_or_create("payments-api", "payments")
    assert first.id == second.id


def test_same_content_hash_does_not_create_a_second_version(db_session: Session) -> None:
    repo = DocumentRepository(db_session)
    doc = repo.get_or_create(PATH, "runbook")
    first, created_first = repo.add_version(doc.id, HASH_A)
    second, created_second = repo.add_version(doc.id, HASH_A)
    assert created_first is True
    assert created_second is False
    assert first.id == second.id


def test_new_version_becomes_current_and_old_one_is_kept(db_session: Session) -> None:
    repo = DocumentRepository(db_session)
    doc = repo.get_or_create(PATH, "runbook")
    old, _ = repo.add_version(doc.id, HASH_A)
    new, created = repo.add_version(doc.id, HASH_B)
    db_session.refresh(old)
    assert created is True
    assert new.is_current is True
    assert old.is_current is False
    current = repo.get_current_version(doc.id)
    assert current is not None
    assert current.id == new.id


def test_returning_to_older_content_reactivates_that_version(db_session: Session) -> None:
    repo = DocumentRepository(db_session)
    doc = repo.get_or_create(PATH, "runbook")
    first, _ = repo.add_version(doc.id, HASH_A)
    second, _ = repo.add_version(doc.id, HASH_B)
    again, created = repo.add_version(doc.id, HASH_A)
    db_session.refresh(second)
    assert created is False
    assert again.id == first.id
    assert again.is_current is True
    assert second.is_current is False


def test_database_rejects_two_current_versions(db_session: Session) -> None:
    repo = DocumentRepository(db_session)
    doc = repo.get_or_create(PATH, "runbook")
    repo.add_version(doc.id, HASH_A)
    db_session.add(DocumentVersion(document_id=doc.id, content_hash=HASH_B, is_current=True))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_deleting_a_document_cascades_in_the_database(db_session: Session) -> None:
    documents = DocumentRepository(db_session)
    chunks = ChunkRepository(db_session)
    doc = documents.get_or_create(PATH, "runbook")
    version, _ = documents.add_version(doc.id, HASH_A)
    chunks.add_many(
        version.id,
        [
            NewChunk("Runbook > Diagnosis", "Check the last deploy.", position=0),
            NewChunk("Runbook > Fix", "Roll back the release.", position=1),
        ],
    )
    assert len(chunks.list_by_version(version.id)) == 2

    # SQL brut : on teste la règle ON DELETE CASCADE de la base, pas celle de l'ORM.
    db_session.execute(text("DELETE FROM documents WHERE id = :id"), {"id": doc.id})

    assert db_session.scalar(select(func.count()).select_from(DocumentVersion)) == 0
    assert db_session.scalar(select(func.count()).select_from(Chunk)) == 0


def test_chunks_are_listed_in_order_and_tsv_is_generated(db_session: Session) -> None:
    documents = DocumentRepository(db_session)
    chunks = ChunkRepository(db_session)
    doc = documents.get_or_create(PATH, "runbook")
    version, _ = documents.add_version(doc.id, HASH_A)
    chunks.add_many(
        version.id,
        [
            NewChunk("Runbook > Fix", "Restarting the payment worker", position=1),
            NewChunk("Runbook > Diagnosis", "Check the database", position=0),
        ],
    )

    rows = chunks.list_by_version(version.id)
    assert [row.position for row in rows] == [0, 1]

    query = func.plainto_tsquery("english", "restart")
    matches = db_session.scalars(select(Chunk.position).where(Chunk.tsv.bool_op("@@")(query))).all()
    assert list(matches) == [1]
