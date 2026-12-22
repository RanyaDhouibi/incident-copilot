import argparse

import pytest
from sqlalchemy.orm import Session

from copilot.cli import build_parser, create_key, list_keys, revoke_key
from copilot.repositories.api_keys import ApiKeyRepository
from copilot.services.api_keys import hash_key


def parse(*argv: str) -> argparse.Namespace:
    return build_parser().parse_args(argv)


def test_create_key_shows_the_key_once_and_stores_only_its_hash(
    db_session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    create_key(db_session, parse("create-key", "--name", "oncall-bot"))

    output = capsys.readouterr().out
    key = next(line for line in output.splitlines() if line.startswith("icp_"))
    stored = ApiKeyRepository(db_session).find_active(hash_key(key))
    assert stored is not None
    assert stored.name == "oncall-bot"
    assert stored.role == "reader"
    assert stored.key_hash != key


def test_create_key_accepts_the_admin_role(db_session: Session) -> None:
    create_key(db_session, parse("create-key", "--name", "boss", "--role", "admin"))

    assert ApiKeyRepository(db_session).list_all()[0].role == "admin"


def test_create_key_refuses_an_empty_name(db_session: Session) -> None:
    with pytest.raises(ValueError, match="1 to 100"):
        create_key(db_session, parse("create-key", "--name", "   "))

    assert ApiKeyRepository(db_session).list_all() == []


def test_unknown_role_is_refused_by_the_parser() -> None:
    with pytest.raises(SystemExit):
        parse("create-key", "--name", "x", "--role", "owner")


def test_revoke_key_stops_the_key_from_working(
    db_session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    key = ApiKeyRepository(db_session).add("bot", "reader", hash_key("icp_x"))

    revoke_key(db_session, parse("revoke-key", str(key.id)))

    assert ApiKeyRepository(db_session).find_active(hash_key("icp_x")) is None
    assert "revoked" in capsys.readouterr().out


def test_revoke_unknown_key_fails(db_session: Session) -> None:
    with pytest.raises(ValueError, match="No key"):
        revoke_key(db_session, parse("revoke-key", "99999"))


def test_list_keys_never_prints_the_hash(
    db_session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    ApiKeyRepository(db_session).add("bot", "admin", hash_key("icp_y"))

    list_keys(db_session)

    output = capsys.readouterr().out
    assert "bot" in output
    assert "admin" in output
    assert hash_key("icp_y") not in output


def test_list_keys_says_when_there_is_none(
    db_session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    list_keys(db_session)

    assert "No API key" in capsys.readouterr().out
