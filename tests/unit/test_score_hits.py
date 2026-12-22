import pytest

from copilot.providers.rerankers import FakeReranker, Reranker
from copilot.services.search import SearchHit, SearchService

META = {
    "service": "payments-api",
    "doc_type": "runbook",
    "section_type": "procedure",
    "error_codes": [],
}


def make_hit(chunk_id: int, content: str) -> SearchHit:
    return SearchHit(chunk_id, "runbooks/a.md", "Runbook > Fix", content, 0.5, META)


def make_service(reranker: Reranker | None) -> SearchService:
    service = object.__new__(SearchService)  # scoring hits needs no database
    service.reranker = reranker
    return service


def test_scores_are_added_and_the_order_is_kept() -> None:
    hits = [make_hit(1, "Unrelated text about billing."), make_hit(2, "Restart the payments pod.")]
    scored = make_service(FakeReranker()).score_hits("restart payments pod", hits)
    assert [hit.chunk_id for hit in scored] == [1, 2]
    first, second = scored[0].rerank_score, scored[1].rerank_score
    assert first is not None and second is not None
    assert second > first
    assert scored[0].score == 0.5


def test_scoring_without_a_reranker_is_an_error() -> None:
    with pytest.raises(ValueError):
        make_service(None).score_hits("q", [make_hit(1, "x")])
