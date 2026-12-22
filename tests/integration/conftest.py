from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from copilot.core.config import get_settings
from copilot.repositories.api_keys import ApiKeyRepository
from copilot.services.api_keys import generate_key, hash_key

ROOT = Path(__file__).resolve().parents[2]
TEST_DB_NAME = "copilot_test"


@pytest.fixture(scope="session")
def test_database_url() -> str:
    """Même serveur que la base de dev, mais une base distincte."""
    url = make_url(get_settings().database_url).set(database=TEST_DB_NAME)
    return url.render_as_string(hide_password=False)


@pytest.fixture(scope="session")
def test_engine(test_database_url: str) -> Iterator[Engine]:
    """Recrée la base de test, applique les migrations, puis fournit un engine."""
    admin_url = make_url(test_database_url).set(database="postgres")
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DB_NAME} WITH (FORCE)"))
        conn.execute(text(f"CREATE DATABASE {TEST_DB_NAME}"))
    admin_engine.dispose()

    # alembic/env.py lit l'URL via get_settings() : on la redirige vers la base de test.
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", test_database_url)
        get_settings.cache_clear()
        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(ROOT / "alembic"))
        command.upgrade(cfg, "head")
    get_settings.cache_clear()

    engine = create_engine(test_database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(test_engine: Engine) -> Iterator[Session]:
    """Une session par test, dans une transaction annulée à la fin."""
    connection = test_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def make_api_key(db_session: Session) -> Callable[[str], str]:
    """Return a function that creates an active key with a role and returns the key itself."""

    def make(role: str = "reader") -> str:
        key = generate_key()
        ApiKeyRepository(db_session).add(f"test-{role}", role, hash_key(key))
        return key

    return make


@pytest.fixture
def client(app: FastAPI, make_api_key: Callable[[str], str]) -> Iterator[TestClient]:
    """Client of the API tests. It sends an admin key, so that the tests can focus on what
    the endpoints do. The access rules have their own tests, in test_api_access.py."""
    headers = {"X-API-Key": make_api_key("admin")}
    with TestClient(app, headers=headers) as test_client:  # `with` runs the lifespan
        yield test_client
