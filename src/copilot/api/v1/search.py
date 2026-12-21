from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from copilot.api.deps import get_provider
from copilot.db.session import get_db
from copilot.providers.embeddings import EmbeddingProvider
from copilot.services.search import DEFAULT_MODE, SearchHit, SearchMode, SearchService

router = APIRouter(tags=["search"])

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class SearchRequest(BaseModel):
    query: Question = Field(description="The question, in natural language.")
    limit: int = Field(default=5, ge=1, le=20, description="Maximum number of results.")
    service: str | None = Field(default=None, description="Only keep chunks of this service.")
    doc_type: str | None = Field(
        default=None, description="Only keep chunks of this document type (runbook, postmortem...)."
    )
    mode: SearchMode = Field(
        default=DEFAULT_MODE, description="Search strategy. The default was chosen by evaluation."
    )


class SearchResult(BaseModel):
    chunk_id: int
    source_path: str
    heading_path: str
    content: str
    score: float = Field(
        description="Relevance score; a cosine similarity in vector and codes modes."
    )
    service: str | None
    doc_type: str | None
    last_reviewed: str | None
    warning: str | None = Field(
        default=None, description="Set when the changelog has newer entries."
    )


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]


def to_result(hit: SearchHit) -> SearchResult:
    meta: dict[str, Any] = hit.meta
    return SearchResult(
        chunk_id=hit.chunk_id,
        source_path=hit.source_path,
        heading_path=hit.heading_path,
        content=hit.content,
        score=round(hit.score, 4),
        service=meta.get("service"),
        doc_type=meta.get("doc_type"),
        last_reviewed=meta.get("last_reviewed"),
        warning=hit.warning,
    )


@router.post("/search", response_model=SearchResponse)
def search(
    request: SearchRequest,
    db: Session = Depends(get_db),
    provider: EmbeddingProvider = Depends(get_provider),
) -> SearchResponse:
    hits = SearchService(db, provider).search(
        request.query,
        request.limit,
        request.service,
        mode=request.mode,
        doc_type=request.doc_type,
    )
    return SearchResponse(query=request.query, results=[to_result(hit) for hit in hits])
