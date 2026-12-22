from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from copilot.db.models import Answer, Feedback, Query


@dataclass(frozen=True)
class UsageCounts:
    answers: int
    abstained_weak_evidence: int
    abstained_model: int
    answered: int
    answered_verified: int
    tokens_in: int
    tokens_out: int
    average_latency_ms: float | None
    feedback_useful: int
    feedback_not_useful: int


class UsageRepository:
    """Counts what the answer log holds. Read only."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def counts(self, since: datetime) -> UsageCounts:
        answers = self.session.execute(
            select(
                func.count(Answer.id),
                func.count(Answer.id).filter(Answer.reason == "weak_evidence"),
                func.count(Answer.id).filter(Answer.reason == "model"),
                func.count(Answer.id).filter(Answer.abstained.is_(False)),
                func.count(Answer.id).filter(
                    Answer.abstained.is_(False), Answer.verified.is_(True)
                ),
                func.coalesce(func.sum(Answer.tokens_in), 0),
                func.coalesce(func.sum(Answer.tokens_out), 0),
                func.avg(Query.latency_ms),
            )
            .select_from(Answer)
            .join(Query, Query.id == Answer.query_id)
            .where(Answer.created_at >= since)
        ).one()
        feedback = self.session.execute(
            select(
                func.count(Feedback.id).filter(Feedback.rating == 1),
                func.count(Feedback.id).filter(Feedback.rating == -1),
            )
            .select_from(Feedback)
            .join(Answer, Answer.id == Feedback.answer_id)
            .where(Answer.created_at >= since)
        ).one()
        return UsageCounts(
            answers=int(answers[0]),
            abstained_weak_evidence=int(answers[1]),
            abstained_model=int(answers[2]),
            answered=int(answers[3]),
            answered_verified=int(answers[4]),
            tokens_in=int(answers[5]),
            tokens_out=int(answers[6]),
            average_latency_ms=None if answers[7] is None else float(answers[7]),
            feedback_useful=int(feedback[0]),
            feedback_not_useful=int(feedback[1]),
        )
