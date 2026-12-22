from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from copilot.db.session import get_db
from copilot.repositories.feedback import FeedbackRepository

router = APIRouter(tags=["feedback"])

# The identifier is a PostgreSQL integer: a larger number would make the database fail.
AnswerId = Annotated[int, Path(ge=1, le=2_147_483_647, description="Identifier of the answer.")]
Comment = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]


class FeedbackRequest(BaseModel):
    rating: Literal[-1, 1] = Field(description="1 if the answer was useful, -1 if it was not.")
    comment: Comment | None = Field(default=None, description="Optional, 1000 characters at most.")


class FeedbackResponse(BaseModel):
    feedback_id: int
    answer_id: int
    rating: int


@router.post("/answers/{answer_id}/feedback", response_model=FeedbackResponse, status_code=201)
def add_feedback(
    answer_id: AnswerId, request: FeedbackRequest, db: Session = Depends(get_db)
) -> FeedbackResponse:
    repository = FeedbackRepository(db)
    if not repository.answer_exists(answer_id):
        raise HTTPException(status_code=404, detail="answer not found")
    feedback_id = repository.add(answer_id, request.rating, request.comment or None)
    db.commit()
    return FeedbackResponse(feedback_id=feedback_id, answer_id=answer_id, rating=request.rating)
