from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from copilot.api.deps import get_provider
from copilot.db.session import get_db
from copilot.providers.embeddings import EmbeddingProvider
from copilot.services.incidents import find_similar_incidents
from copilot.services.search import SearchService

router = APIRouter(tags=["incidents"])

Description = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)
]


class SimilarIncidentRequest(BaseModel):
    query: Description = Field(description="What the engineer observes, in natural language.")
    limit: int = Field(default=3, ge=1, le=10, description="Maximum number of incidents.")
    service: str | None = Field(default=None, description="Only incidents of this service.")


class IncidentItem(BaseModel):
    incident_id: str | None
    title: str
    service: str | None
    severity: str | None
    incident_date: str | None
    source_path: str
    matched_section: str = Field(description="The section of the postmortem that matches best.")
    matched_text: str
    score: float = Field(
        description="Cosine similarity of the best passage. It does not say that nothing "
        "comparable exists: the closest incidents are always returned."
    )


class SimilarIncidentResponse(BaseModel):
    query: str
    incidents: list[IncidentItem]


@router.post("/similar-incidents", response_model=SimilarIncidentResponse)
def similar_incidents(
    request: SimilarIncidentRequest,
    db: Session = Depends(get_db),
    provider: EmbeddingProvider = Depends(get_provider),
) -> SimilarIncidentResponse:
    found = find_similar_incidents(
        SearchService(db, provider), request.query, request.limit, request.service
    )
    items = [IncidentItem(**{**asdict(item), "score": round(item.score, 4)}) for item in found]
    return SimilarIncidentResponse(query=request.query, incidents=items)
