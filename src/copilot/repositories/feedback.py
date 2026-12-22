from sqlalchemy.orm import Session

from copilot.db.models import Answer, Feedback


class FeedbackRepository:
    """Stores the feedback of users on answers. Like the others, it never commits."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def answer_exists(self, answer_id: int) -> bool:
        return self.session.get(Answer, answer_id) is not None

    def add(self, answer_id: int, rating: int, comment: str | None) -> int:
        """Store one feedback and return its identifier."""
        feedback = Feedback(answer_id=answer_id, rating=rating, comment=comment)
        self.session.add(feedback)
        self.session.flush()
        return feedback.id
