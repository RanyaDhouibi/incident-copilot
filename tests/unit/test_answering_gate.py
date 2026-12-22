from dataclasses import replace

import pytest

from copilot.providers.llm import MockLLM
from copilot.services.answering import ABSTENTION_MESSAGE, AnswerService
from copilot.services.search import CANDIDATES, SearchHit

GOOD = [5.0, 4.0, 3.0, 2.0, 1.0, 0.0]


def make_hit(number: int) -> SearchHit:
    return SearchHit(
        chunk_id=number,
        source_path=f"runbooks/doc{number}.md",
        heading_path="Runbook > Fix",
        content=f"Restart pod number {number}.",
        score=0.5,
        meta={},
    )


class StubRetriever:
    """Returns fixed hits and fixed reranker scores; remembers how it was called."""

    def __init__(self, scores: list[float]) -> None:
        self.scores = scores
        self.hits = [make_hit(i) for i in range(1, len(scores) + 1)]
        self.calls: list[tuple[int, str | None, str | None]] = []

    def search(
        self,
        query: str,
        limit: int,
        *,
        service: str | None = None,
        doc_type: str | None = None,
    ) -> list[SearchHit]:
        self.calls.append((limit, service, doc_type))
        return self.hits[:limit]

    def score_hits(self, query: str, hits: list[SearchHit]) -> list[SearchHit]:
        return [replace(hit, rerank_score=self.scores[hit.chunk_id - 1]) for hit in hits]


def test_weak_evidence_abstains_without_calling_the_model() -> None:
    llm = MockLLM()
    answer = AnswerService(StubRetriever([-3.0, -5.0, -6.0]), llm).answer("What now?")
    assert answer.abstained
    assert answer.reason == "weak_evidence"
    assert answer.text == ABSTENTION_MESSAGE
    assert answer.best_score == -3.0
    assert answer.prompt_tokens == 0
    assert answer.verified
    assert llm.calls == []


def test_cited_answer_is_returned_and_verified() -> None:
    reply = "Restart the pod first [1]. Then check the logs [2]."
    llm = MockLLM([reply])
    answer = AnswerService(StubRetriever(GOOD), llm).answer("What now?", limit=3)
    assert not answer.abstained
    assert answer.reason is None
    assert answer.text == reply
    assert len(answer.sources) == 3
    assert answer.verified
    assert answer.prompt_tokens > 0


def test_the_model_can_abstain() -> None:
    answer = AnswerService(StubRetriever(GOOD), MockLLM(["NO_ANSWER"])).answer("What now?")
    assert answer.abstained
    assert answer.reason == "model"
    assert answer.text == ABSTENTION_MESSAGE
    assert answer.verified


def test_invalid_citation_is_returned_but_not_verified() -> None:
    llm = MockLLM(["Restart the pod now [9]."])
    answer = AnswerService(StubRetriever(GOOD), llm).answer("What now?")
    assert not answer.abstained
    assert answer.text == "Restart the pod now [9]."
    assert answer.check is not None
    assert answer.check.invalid == (9,)
    assert not answer.verified


def test_the_gate_looks_at_the_whole_pool_but_the_model_sees_the_first_five() -> None:
    llm = MockLLM()
    answer = AnswerService(StubRetriever([-9.0] * 5 + [3.0]), llm).answer("What now?")
    assert answer.best_score == 3.0
    assert len(llm.calls) == 1
    assert [hit.chunk_id for hit in answer.sources] == [1, 2, 3, 4, 5]


def test_search_asks_for_the_whole_pool() -> None:
    retriever = StubRetriever(GOOD)
    service = AnswerService(retriever, MockLLM())
    service.answer("What now?", limit=5)
    service.answer("What now?", limit=30)
    assert [call[0] for call in retriever.calls] == [CANDIDATES, 30]


def test_filters_are_passed_to_the_search() -> None:
    retriever = StubRetriever(GOOD)
    AnswerService(retriever, MockLLM()).answer("Q?", service="payments-api", doc_type="runbook")
    assert retriever.calls[0][1:] == ("payments-api", "runbook")


def test_threshold_is_honoured() -> None:
    answer = AnswerService(StubRetriever([3.0]), MockLLM(), threshold=5.0).answer("What now?")
    assert answer.abstained
    assert answer.reason == "weak_evidence"


def test_no_candidates_abstains() -> None:
    answer = AnswerService(StubRetriever([]), MockLLM()).answer("What now?")
    assert answer.abstained
    assert answer.reason == "weak_evidence"
    assert answer.best_score == float("-inf")
    assert answer.sources == ()


def test_bad_input_is_rejected() -> None:
    service = AnswerService(StubRetriever(GOOD), MockLLM())
    with pytest.raises(ValueError):
        service.answer("   ")
    with pytest.raises(ValueError):
        service.answer("What now?", limit=0)
