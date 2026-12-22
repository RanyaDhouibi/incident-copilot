from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from copilot.db.models import Answer, Feedback, Query


@dataclass(frozen=True)
class LogCounts:
    queries: int
    answers: int
    feedback: int


class RetentionRepository:
    """Counts and deletes the old rows of the log. Like the others, it never commits."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def count_older_than(self, cutoff: datetime) -> LogCounts:
        """Count the questions made before the cutoff, with their answers and feedback."""
        old = Query.created_at < cutoff
        queries = select(func.count()).select_from(Query).where(old)
        answers = (
            select(func.count())
            .select_from(Answer)
            .join(Query, Answer.query_id == Query.id)
            .where(old)
        )
        feedback = (
            select(func.count())
            .select_from(Feedback)
            .join(Answer, Feedback.answer_id == Answer.id)
            .join(Query, Answer.query_id == Query.id)
            .where(old)
        )
        return LogCounts(
            queries=self.session.scalar(queries) or 0,
            answers=self.session.scalar(answers) or 0,
            feedback=self.session.scalar(feedback) or 0,
        )

    def delete_older_than(self, cutoff: datetime) -> None:
        """Delete the old questions. The database deletes their answers and feedback."""
        self.session.execute(delete(Query).where(Query.created_at < cutoff))
        self.session.flush()
