"""Answers a question from the documentation, or says that it cannot."""

import logging
from dataclasses import dataclass
from typing import Literal, Protocol

from copilot.providers.llm import LLMProvider
from copilot.services.citations import AnswerCheck, normalise_output, verify_answer
from copilot.services.injection import find_injection
from copilot.services.prompting import build_messages
from copilot.services.search import CANDIDATES, SearchHit

logger = logging.getLogger(__name__)

# Measured in E6 (data/eval/README.md): on the best reranker score of the 20 candidates,
# this threshold caught 4 of 6 unanswerable questions and lost 3 of 63 answerable ones.
ABSTENTION_THRESHOLD = -1.0
ABSTENTION_MESSAGE = "The documentation does not contain enough evidence to answer this question."

AbstentionReason = Literal["weak_evidence", "model"]


@dataclass(frozen=True)
class ExcludedSource:
    """A retrieved passage kept out of the prompt because it looked like an attack."""

    source_path: str
    heading_path: str
    reasons: tuple[str, ...]


def split_flagged(hits: list[SearchHit]) -> tuple[list[SearchHit], tuple[ExcludedSource, ...]]:
    """Separate the passages that look like an attack from the others.

    The heading goes into the prompt with the text, so it is scanned too.
    """
    clean: list[SearchHit] = []
    excluded: list[ExcludedSource] = []
    for hit in hits:
        reasons = find_injection(f"{hit.heading_path}\n{hit.content}")
        if reasons:
            logger.warning(
                "Passage left out of the prompt (%s): %s - %s",
                ", ".join(reasons),
                hit.source_path,
                hit.heading_path,
            )
            excluded.append(ExcludedSource(hit.source_path, hit.heading_path, reasons))
        else:
            clean.append(hit)
    return clean, tuple(excluded)


class Retriever(Protocol):
    """What the answer service needs from the search (a SearchService fits)."""

    def search(
        self,
        query: str,
        limit: int,
        *,
        service: str | None = None,
        doc_type: str | None = None,
    ) -> list[SearchHit]: ...

    def score_hits(self, query: str, hits: list[SearchHit]) -> list[SearchHit]: ...


@dataclass(frozen=True)
class Answer:
    question: str
    text: str
    abstained: bool
    reason: AbstentionReason | None
    sources: tuple[SearchHit, ...]
    best_score: float
    check: AnswerCheck | None
    prompt_tokens: int
    completion_tokens: int
    excluded: tuple[ExcludedSource, ...] = ()

    @property
    def verified(self) -> bool:
        """An abstention is always fine; an answer needs valid citations."""
        return self.abstained or (self.check is not None and self.check.is_valid)


class AnswerService:
    """Search, then a gate on the evidence, then the model, then the citation check."""

    def __init__(
        self,
        retriever: Retriever,
        llm: LLMProvider,
        threshold: float = ABSTENTION_THRESHOLD,
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.threshold = threshold

    def answer(
        self,
        question: str,
        limit: int = 5,
        service: str | None = None,
        doc_type: str | None = None,
    ) -> Answer:
        if not question.strip():
            raise ValueError("the question must not be empty")
        if limit < 1:
            raise ValueError("the limit must be at least 1")
        # The gate looks at the best of the whole pool, as it was measured in E6.
        found = self.retriever.search(
            question, max(limit, CANDIDATES), service=service, doc_type=doc_type
        )
        # Passages that look like an attack are removed before the gate: a poisoned passage
        # must not be able to make the evidence look strong.
        candidates, excluded = split_flagged(found)
        scored = self.retriever.score_hits(question, candidates)
        values = [hit.rerank_score for hit in scored if hit.rerank_score is not None]
        best = max(values) if values else float("-inf")
        sources = tuple(scored[:limit])
        if best < self.threshold:
            return Answer(
                question,
                ABSTENTION_MESSAGE,
                True,
                "weak_evidence",
                sources,
                best,
                None,
                0,
                0,
                excluded,
            )
        response = self.llm.complete(build_messages(question, sources))
        shown = "\n".join(f"{hit.heading_path}\n{hit.content}" for hit in sources)
        text = normalise_output(response.text)
        check = verify_answer(text, len(sources), shown)
        if check.abstained:
            return Answer(
                question,
                ABSTENTION_MESSAGE,
                True,
                "model",
                sources,
                best,
                check,
                response.prompt_tokens,
                response.completion_tokens,
                excluded,
            )
        return Answer(
            question,
            text,
            False,
            None,
            sources,
            best,
            check,
            response.prompt_tokens,
            response.completion_tokens,
            excluded,
        )
