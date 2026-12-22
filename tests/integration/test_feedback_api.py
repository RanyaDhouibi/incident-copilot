from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from copilot.db.models import Feedback
from copilot.db.session import get_db
from copilot.repositories.answers import AnswerRecord, AnswerRepository

pytestmark = pytest.mark.integration


@pytest.fixture
def feedback_setup(app: FastAPI, db_session: Session) -> Iterator[None]:
    app.dependency_overrides[get_db] = lambda: db_session
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def answer_id(db_session: Session) -> int:
    record = AnswerRecord(
        question="What now?",
        filters={},
        latency_ms=5,
        body="Restart the pods [1].",
        abstained=False,
        reason=None,
        verified=True,
        model="mock",
        best_score=3.0,
        sources=[],
        tokens_in=10,
        tokens_out=3,
    )
    return AnswerRepository(db_session).add(record)


def url(identifier: int) -> str:
    return f"/api/v1/answers/{identifier}/feedback"


def count_feedback(db_session: Session) -> int | None:
    return db_session.scalar(select(func.count()).select_from(Feedback))


def test_useful_feedback_is_stored(
    client: TestClient, feedback_setup: None, answer_id: int, db_session: Session
) -> None:
    response = client.post(url(answer_id), json={"rating": 1, "comment": "Worked"})
    assert response.status_code == 201
    body = response.json()
    assert body["answer_id"] == answer_id
    assert body["rating"] == 1
    row = db_session.get(Feedback, body["feedback_id"])
    assert row is not None
    assert row.answer_id == answer_id
    assert row.rating == 1
    assert row.comment == "Worked"


def test_feedback_without_comment_keeps_no_comment(
    client: TestClient, feedback_setup: None, answer_id: int, db_session: Session
) -> None:
    body = client.post(url(answer_id), json={"rating": -1}).json()
    row = db_session.get(Feedback, body["feedback_id"])
    assert row is not None
    assert row.rating == -1
    assert row.comment is None


def test_blank_comment_is_stored_as_no_comment(
    client: TestClient, feedback_setup: None, answer_id: int, db_session: Session
) -> None:
    body = client.post(url(answer_id), json={"rating": 1, "comment": "   "}).json()
    row = db_session.get(Feedback, body["feedback_id"])
    assert row is not None
    assert row.comment is None


def test_several_feedbacks_on_one_answer_are_allowed(
    client: TestClient, feedback_setup: None, answer_id: int, db_session: Session
) -> None:
    first = client.post(url(answer_id), json={"rating": 1}).json()["feedback_id"]
    second = client.post(url(answer_id), json={"rating": -1}).json()["feedback_id"]
    assert first != second
    assert count_feedback(db_session) == 2


def test_unknown_answer_is_a_404_and_stores_nothing(
    client: TestClient, feedback_setup: None, answer_id: int, db_session: Session
) -> None:
    before = count_feedback(db_session)
    response = client.post(url(answer_id + 1000), json={"rating": 1})
    assert response.status_code == 404
    assert count_feedback(db_session) == before


@pytest.mark.parametrize(
    "payload",
    [
        {"rating": 0},
        {"rating": 2},
        {"rating": "great"},
        {},
        {"rating": 1, "comment": "x" * 1001},
    ],
)
def test_invalid_feedback_is_rejected_with_422(
    client: TestClient, feedback_setup: None, answer_id: int, payload: dict[str, object]
) -> None:
    assert client.post(url(answer_id), json=payload).status_code == 422


@pytest.mark.parametrize("identifier", [0, -3, 2_147_483_648])
def test_out_of_range_identifier_is_rejected_with_422(
    client: TestClient, feedback_setup: None, identifier: int
) -> None:
    assert client.post(url(identifier), json={"rating": 1}).status_code == 422
