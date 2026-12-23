import math
import time
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from copilot.api.deps import (
    get_abstention_threshold,
    get_llm_provider,
    get_provider,
    get_reranker_provider,
)
from copilot.db.session import get_db
from copilot.providers.embeddings import EmbeddingProvider
from copilot.providers.llm import LLMError, LLMProvider
from copilot.providers.rerankers import Reranker
from copilot.repositories.answers import AnswerRecord, AnswerRepository
from copilot.services.answering import Answer, AnswerService
from copilot.services.search import SearchHit, SearchService

router = APIRouter(tags=["answer"])

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class AnswerRequest(BaseModel):
    query: Question = Field(description="The question, in natural language.")
    limit: int = Field(default=5, ge=1, le=10, description="Number of sources given to the model.")
    service: str | None = Field(default=None, description="Only use chunks of this service.")
    doc_type: str | None = Field(
        default=None, description="Only use chunks of this document type (runbook, postmortem...)."
    )


class AnswerSource(BaseModel):
    number: int = Field(description="The number the answer uses to cite this source, as [1].")
    chunk_id: int
    source_path: str
    heading_path: str
    content: str
    service: str | None
    doc_type: str | None
    last_reviewed: str | None
    rerank_score: float | None
    warning: str | None = Field(
        default=None, description="Set when the changelog has newer entries."
    )


class ExcludedPassage(BaseModel):
    source_path: str
    heading_path: str
    reasons: list[str] = Field(description="The patterns that flagged the passage.")


class CitationReport(BaseModel):
    cited: list[int]
    invalid: list[int] = Field(description="Cited numbers that match no source.")
    uncited_statements: list[str] = Field(description="Claims that carry no citation.")
    foreign_links: list[str] = Field(
        default_factory=list, description="Links of the answer that are in no source."
    )


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int


class AnswerResponse(BaseModel):
    query: str
    text: str
    abstained: bool
    reason: Literal["weak_evidence", "model"] | None = Field(
        description="Why there is no answer: the evidence was weak, or the model found nothing."
    )
    verified: bool = Field(description="True for an abstention, or when every citation checks out.")
    model: str = Field(description="The language model that wrote the text ('mock' is scripted).")
    best_score: float | None = Field(description="Best reranker score; null without any candidate.")
    sources: list[AnswerSource] = Field(description="Also returned on an abstention.")
    excluded_sources: list[ExcludedPassage] = Field(
        default_factory=list,
        description="Passages left out of the prompt because they looked like an attack.",
    )
    citations: CitationReport | None = Field(description="Null when the model was not called.")
    usage: Usage
    answer_id: int = Field(description="Identifier to attach feedback to this answer.")


def to_source(number: int, hit: SearchHit) -> AnswerSource:
    meta: dict[str, Any] = hit.meta
    return AnswerSource(
        number=number,
        chunk_id=hit.chunk_id,
        source_path=hit.source_path,
        heading_path=hit.heading_path,
        content=hit.content,
        service=meta.get("service"),
        doc_type=meta.get("doc_type"),
        last_reviewed=meta.get("last_reviewed"),
        rerank_score=None if hit.rerank_score is None else round(hit.rerank_score, 4),
        warning=hit.warning,
    )


def to_response(query: str, result: Answer, model: str, answer_id: int) -> AnswerResponse:
    check = result.check
    return AnswerResponse(
        query=query,
        text=result.text,
        abstained=result.abstained,
        reason=result.reason,
        verified=result.verified,
        model=model,
        answer_id=answer_id,
        best_score=round(result.best_score, 4) if math.isfinite(result.best_score) else None,
        sources=[to_source(number, hit) for number, hit in enumerate(result.sources, start=1)],
        excluded_sources=[
            ExcludedPassage(
                source_path=item.source_path,
                heading_path=item.heading_path,
                reasons=list(item.reasons),
            )
            for item in result.excluded
        ],
        citations=None
        if check is None
        else CitationReport(
            cited=list(check.cited),
            invalid=list(check.invalid),
            uncited_statements=list(check.uncited),
            foreign_links=list(check.foreign_links),
        ),
        usage=Usage(prompt_tokens=result.prompt_tokens, completion_tokens=result.completion_tokens),
    )


def to_record(request: AnswerRequest, result: Answer, model: str, latency_ms: int) -> AnswerRecord:
    cited = set(result.check.cited) if result.check else set()
    return AnswerRecord(
        question=request.query,
        filters={"limit": request.limit, "service": request.service, "doc_type": request.doc_type},
        latency_ms=latency_ms,
        body=result.text,
        abstained=result.abstained,
        reason=result.reason,
        verified=result.verified,
        model=model,
        best_score=result.best_score if math.isfinite(result.best_score) else None,
        sources=[
            {"number": number, "chunk_id": hit.chunk_id, "cited": number in cited}
            for number, hit in enumerate(result.sources, start=1)
        ],
        tokens_in=result.prompt_tokens,
        tokens_out=result.completion_tokens,
    )


@router.post(
    "/answer",
    response_model=AnswerResponse,
    responses={502: {"description": "The language model service failed."}},
)
def answer(
    request: AnswerRequest,
    db: Session = Depends(get_db),
    provider: EmbeddingProvider = Depends(get_provider),
    reranker: Reranker = Depends(get_reranker_provider),
    llm: LLMProvider = Depends(get_llm_provider),
    threshold: float = Depends(get_abstention_threshold),
) -> AnswerResponse:
    service = AnswerService(SearchService(db, provider, reranker), llm, threshold)
    started = time.perf_counter()
    try:
        result = service.answer(request.query, request.limit, request.service, request.doc_type)
    except LLMError as error:
        raise HTTPException(status_code=502, detail=str(error)) from None
    latency_ms = round((time.perf_counter() - started) * 1000)
    answer_id = AnswerRepository(db).add(to_record(request, result, llm.name, latency_ms))
    db.commit()
    return to_response(request.query, result, llm.name, answer_id)
