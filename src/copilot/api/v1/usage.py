from dataclasses import asdict
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from copilot.core.config import Settings, get_settings
from copilot.db.session import get_db
from copilot.repositories.usage import UsageRepository
from copilot.services.usage import summarize_usage

router = APIRouter(tags=["usage"])


class UsageResponse(BaseModel):
    days: int
    since: datetime
    answers: int
    answered: int
    answered_verified: int
    answered_unverified: int
    abstained_weak_evidence: int
    abstained_model: int
    tokens_in: int
    tokens_out: int
    estimated_cost_usd: float = Field(
        description="Computed now from the stored tokens and the current prices."
    )
    average_latency_ms: float | None
    feedback_useful: int
    feedback_not_useful: int
    input_price_per_million: float
    output_price_per_million: float


@router.get("/usage", response_model=UsageResponse)
def usage(
    days: Annotated[int, Query(ge=1, le=365, description="Length of the period.")] = 7,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UsageResponse:
    summary = summarize_usage(
        UsageRepository(db),
        days,
        settings.llm_input_price_per_million,
        settings.llm_output_price_per_million,
        now=datetime.now(UTC),
    )
    return UsageResponse(**asdict(summary))
