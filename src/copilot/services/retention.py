"""Retention of the log of questions and answers.

The log keeps the text of the questions and of the answers in clear. Questions asked during an
incident can contain names of customers or identifiers, so the log must not live forever.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from copilot.repositories.retention import RetentionRepository

DEFAULT_RETENTION_DAYS = 30


@dataclass(frozen=True)
class RetentionReport:
    cutoff: datetime
    queries: int
    answers: int
    feedback: int
    deleted: bool


def apply_retention(
    session: Session, days: int, *, dry_run: bool = False, now: datetime | None = None
) -> RetentionReport:
    """Delete the questions older than `days` days, with their answers and feedback.

    With `dry_run`, only count them. The caller commits.
    """
    if days < 1:
        raise ValueError("The retention must be at least 1 day")
    cutoff = (now or datetime.now(UTC)) - timedelta(days=days)
    repository = RetentionRepository(session)
    counts = repository.count_older_than(cutoff)
    if not dry_run:
        repository.delete_older_than(cutoff)
    return RetentionReport(
        cutoff=cutoff,
        queries=counts.queries,
        answers=counts.answers,
        feedback=counts.feedback,
        deleted=not dry_run,
    )
