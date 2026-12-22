from datetime import datetime

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from copilot.repositories.api_keys import ApiKeyRepository
from copilot.services.api_keys import hash_key


def test_added_key_is_found_by_its_hash(db_session: Session) -> None:
    repository = ApiKeyRepository(db_session)
    key = repository.add("alice", "reader", hash_key("icp_alice"))

    found = repository.find_active(hash_key("icp_alice"))

    assert found is not None
    assert found.id == key.id
    assert found.role == "reader"
    assert isinstance(found.created_at, datetime)
    assert found.revoked_at is None


def test_unknown_hash_finds_nothing(db_session: Session) -> None:
    assert ApiKeyRepository(db_session).find_active(hash_key("icp_nobody")) is None


def test_revoked_key_is_no_longer_found(db_session: Session) -> None:
    repository = ApiKeyRepository(db_session)
    key = repository.add("alice", "reader", hash_key("icp_alice"))

    repository.revoke(key.id)

    assert repository.find_active(hash_key("icp_alice")) is None


def test_revoke_tells_what_happened(db_session: Session) -> None:
    repository = ApiKeyRepository(db_session)
    key = repository.add("alice", "reader", hash_key("icp_alice"))

    assert repository.revoke(key.id) == "revoked"
    assert repository.revoke(key.id) == "already_revoked"
    assert repository.revoke(key.id + 999) == "not_found"


def test_database_refuses_an_unknown_role(db_session: Session) -> None:
    with pytest.raises(IntegrityError):
        ApiKeyRepository(db_session).add("alice", "owner", hash_key("icp_alice"))


def test_database_refuses_two_keys_with_the_same_hash(db_session: Session) -> None:
    repository = ApiKeyRepository(db_session)
    repository.add("alice", "reader", hash_key("icp_same"))

    with pytest.raises(IntegrityError):
        repository.add("bob", "reader", hash_key("icp_same"))


def test_list_all_returns_the_keys_in_creation_order(db_session: Session) -> None:
    repository = ApiKeyRepository(db_session)
    repository.add("first", "reader", hash_key("icp_1"))
    repository.add("second", "admin", hash_key("icp_2"))

    assert [key.name for key in repository.list_all()] == ["first", "second"]
