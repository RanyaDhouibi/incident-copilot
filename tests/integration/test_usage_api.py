from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from copilot.core.config import Settings, get_settings
from copilot.db.models import Answer
from copilot.db.session import get_db
from copilot.repositories.answers import AnswerRecord, AnswerRepository
from copilot.repositories.feedback import FeedbackRepository

pytestmark = pytest.mark.integration

URL = "/api/v1/usage"


def make_record(
    *,
    tokens_in: int,
    tokens_out: int,
    latency_ms: int,
    abstained: bool = False,
    reason: str | None = None,
    verified: bool = True,
) -> AnswerRecord:
    return AnswerRecord(
        question="What now?",
        filters={},
        latency_ms=latency_ms,
        body="text",
        abstained=abstained,
        reason=reason,
        verified=verified,
        model="mock",
        best_score=3.0,
        sources=[],
        tokens_in=tokens_in,
        tokens_out=tokens_out,
    )


@pytest.fixture
def usage_setup(app: FastAPI, db_session: Session) -> Iterator[None]:
    prices = Settings(llm_input_price_per_million=3.0, llm_output_price_per_million=15.0)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: prices
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def logged(db_session: Session) -> int:
    """Four answers and three feedbacks. Returns the identifier of the first answer."""
    repository = AnswerRepository(db_session)
    first = repository.add(make_record(tokens_in=1000, tokens_out=500, latency_ms=100))
    repository.add(make_record(tokens_in=200, tokens_out=50, latency_ms=300, verified=False))
    repository.add(
        make_record(
            tokens_in=0, tokens_out=0, latency_ms=20, abstained=True, reason="weak_evidence"
        )
    )
    repository.add(
        make_record(tokens_in=400, tokens_out=10, latency_ms=80, abstained=True, reason="model")
    )
    feedback = FeedbackRepository(db_session)
    feedback.add(first, 1, None)
    feedback.add(first, 1, "Clear")
    feedback.add(first, -1, None)
    return first


def test_counts_of_the_logged_answers(client: TestClient, usage_setup: None, logged: int) -> None:
    body = client.get(URL).json()
    assert body["days"] == 7
    assert body["answers"] == 4
    assert body["answered"] == 2
    assert body["answered_verified"] == 1
    assert body["answered_unverified"] == 1
    assert body["abstained_weak_evidence"] == 1
    assert body["abstained_model"] == 1
    assert body["tokens_in"] == 1600
    assert body["tokens_out"] == 560
    assert body["average_latency_ms"] == 125.0
    assert body["feedback_useful"] == 2
    assert body["feedback_not_useful"] == 1


def test_cost_uses_the_configured_prices(
    client: TestClient, usage_setup: None, logged: int
) -> None:
    body = client.get(URL).json()
    assert body["estimated_cost_usd"] == pytest.approx(0.0132)
    assert body["input_price_per_million"] == 3.0
    assert body["output_price_per_million"] == 15.0


def test_the_period_leaves_out_old_answers(
    client: TestClient, usage_setup: None, logged: int, db_session: Session
) -> None:
    old = AnswerRepository(db_session).add(make_record(tokens_in=100, tokens_out=10, latency_ms=10))
    old_date = datetime.now(UTC) - timedelta(days=10)
    db_session.execute(update(Answer).where(Answer.id == old).values(created_at=old_date))
    assert client.get(URL, params={"days": 7}).json()["answers"] == 4
    assert client.get(URL, params={"days": 30}).json()["answers"] == 5


def test_an_empty_period_gives_zeros(client: TestClient, usage_setup: None) -> None:
    body = client.get(URL).json()
    assert body["answers"] == 0
    assert body["answered"] == 0
    assert body["average_latency_ms"] is None
    assert body["estimated_cost_usd"] == 0.0
    assert body["feedback_useful"] == 0
    assert body["feedback_not_useful"] == 0


@pytest.mark.parametrize("days", [0, 366])
def test_invalid_period_is_rejected_with_422(
    client: TestClient, usage_setup: None, days: int
) -> None:
    assert client.get(URL, params={"days": days}).status_code == 422
