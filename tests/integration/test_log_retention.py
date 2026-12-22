import argparse
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from copilot.cli import build_parser, purge_logs
from copilot.db.models import Answer, ApiKey, Feedback, Query
from copilot.repositories.api_keys import ApiKeyRepository
from copilot.services.api_keys import hash_key
from copilot.services.retention import apply_retention

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


def parse(*argv: str) -> argparse.Namespace:
    return build_parser().parse_args(argv)


def add_log(session: Session, age_days: int) -> None:
    """Add a question with its answer and its feedback, made `age_days` days before NOW."""
    query = Query(question="what to do?", created_at=NOW - timedelta(days=age_days))
    session.add(query)
    session.flush()
    answer = Answer(query_id=query.id, body="restart the pod")
    session.add(answer)
    session.flush()
    session.add(Feedback(answer_id=answer.id, rating=1, comment="thanks"))
    session.flush()


def count(session: Session, model: type) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_old_logs_are_deleted_with_their_answers_and_feedback(db_session: Session) -> None:
    add_log(db_session, age_days=40)
    add_log(db_session, age_days=5)

    report = apply_retention(db_session, days=30, now=NOW)

    assert (report.queries, report.answers, report.feedback) == (1, 1, 1)
    assert report.deleted is True
    assert count(db_session, Query) == 1
    assert count(db_session, Answer) == 1
    assert count(db_session, Feedback) == 1


def test_dry_run_counts_but_deletes_nothing(db_session: Session) -> None:
    add_log(db_session, age_days=40)

    report = apply_retention(db_session, days=30, dry_run=True, now=NOW)

    assert report.queries == 1
    assert report.deleted is False
    assert count(db_session, Query) == 1


def test_nothing_old_gives_zeros(db_session: Session) -> None:
    add_log(db_session, age_days=5)

    report = apply_retention(db_session, days=30, now=NOW)

    assert (report.queries, report.answers, report.feedback) == (0, 0, 0)
    assert count(db_session, Query) == 1


def test_a_retention_below_one_day_is_refused(db_session: Session) -> None:
    add_log(db_session, age_days=40)

    with pytest.raises(ValueError, match="at least 1 day"):
        apply_retention(db_session, days=0, now=NOW)

    assert count(db_session, Query) == 1


def test_the_purge_leaves_the_api_keys_alone(db_session: Session) -> None:
    ApiKeyRepository(db_session).add("bot", "reader", hash_key("icp_z"))
    add_log(db_session, age_days=400)

    apply_retention(db_session, days=1, now=NOW)

    assert count(db_session, Query) == 0
    assert count(db_session, ApiKey) == 1


def test_purge_command_deletes_and_reports(
    db_session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    add_log(db_session, age_days=400)

    purge_logs(db_session, parse("purge-logs", "--days", "30"))

    assert "deleted: questions 1, answers 1, feedback 1" in capsys.readouterr().out
    assert count(db_session, Query) == 0


def test_purge_command_dry_run_only_counts(
    db_session: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    add_log(db_session, age_days=400)

    purge_logs(db_session, parse("purge-logs", "--dry-run"))

    assert "would delete: questions 1, answers 1, feedback 1" in capsys.readouterr().out
    assert count(db_session, Query) == 1


def test_purge_command_refuses_zero_days(db_session: Session) -> None:
    with pytest.raises(ValueError, match="at least 1 day"):
        purge_logs(db_session, parse("purge-logs", "--days", "0"))
