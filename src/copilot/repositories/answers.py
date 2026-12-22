from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from copilot.db.models import Answer, Query


@dataclass(frozen=True)
class AnswerRecord:
    """A question and the answer that was given to it, before they are stored."""

    question: str
    filters: dict[str, Any]
    latency_ms: int
    body: str
    abstained: bool
    reason: str | None
    verified: bool
    model: str
    best_score: float | None
    sources: list[dict[str, Any]]
    tokens_in: int
    tokens_out: int


class AnswerRepository:
    """Stores questions and answers. Like the other repositories, it never commits."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, record: AnswerRecord) -> int:
        """Store the question and its answer, and return the identifier of the answer."""
        query = Query(
            question=record.question, filters=record.filters, latency_ms=record.latency_ms
        )
        self.session.add(query)
        self.session.flush()
        answer = Answer(
            query_id=query.id,
            body=record.body,
            abstained=record.abstained,
            reason=record.reason,
            verified=record.verified,
            model=record.model,
            best_score=record.best_score,
            citations=record.sources,
            tokens_in=record.tokens_in,
            tokens_out=record.tokens_out,
        )
        self.session.add(answer)
        self.session.flush()
        return answer.id
