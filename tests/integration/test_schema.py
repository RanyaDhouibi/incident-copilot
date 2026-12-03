import pytest
from sqlalchemy import Engine, inspect, text
from sqlalchemy.orm import Session

from copilot.db.models import Service

pytestmark = pytest.mark.integration


def test_expected_tables_exist(db_session: Session) -> None:
    names = set(inspect(db_session.connection()).get_table_names())
    expected = {
        "services",
        "documents",
        "document_versions",
        "chunks",
        "queries",
        "answers",
        "feedback",
    }
    assert expected <= names


def test_pgvector_extension_is_installed(db_session: Session) -> None:
    result = db_session.execute(text("SELECT extname FROM pg_extension WHERE extname = 'vector'"))
    assert result.scalar_one_or_none() == "vector"


def test_session_changes_are_not_visible_outside_the_transaction(
    db_session: Session, test_engine: Engine
) -> None:
    db_session.add(Service(name="payments-api", team="payments"))
    db_session.commit()  # relâche un savepoint : rien n'est validé pour de vrai

    with test_engine.connect() as other_connection:
        count = other_connection.execute(text("SELECT count(*) FROM services")).scalar_one()
    assert count == 0
