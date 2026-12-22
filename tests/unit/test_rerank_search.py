from types import SimpleNamespace

import pytest

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.providers.rerankers import FakeReranker
from copilot.repositories.chunks import SimilarChunk
from copilot.services.search import SearchService


def item(chunk_id: int, text: str) -> SimilarChunk:
    chunk = SimpleNamespace(id=chunk_id, heading_path=f"H{chunk_id}", content=text, meta={})
    return SimilarChunk(chunk=chunk, source_path=f"s{chunk_id}.md", score=0.5)  # type: ignore[arg-type]


FOUND = [
    item(1, "purge the pricing cache once per hour"),
    item(2, "roll back the deploy with kubectl rollout undo"),
    item(3, "check the heap usage of the search nodes"),
]
QUESTION = "how do I roll back the deploy"


class StubChunks:
    def __init__(self, found: list[SimilarChunk]) -> None:
        self.found = found
        self.limits: list[int] = []

    def search_similar(self, vector, limit=5, service=None, tsquery=None, doc_type=None):  # type: ignore[no-untyped-def]
        self.limits.append(limit)
        return self.found[:limit]


def service_with(reranker: FakeReranker | None) -> tuple[SearchService, StubChunks]:
    stub = StubChunks(FOUND)
    service = SearchService(None, FakeEmbeddingProvider(), reranker)  # type: ignore[arg-type]
    service.chunks = stub  # type: ignore[assignment]
    return service, stub


def test_the_reranker_puts_the_best_answer_first() -> None:
    service, _ = service_with(FakeReranker())
    hits = service.search(QUESTION, 3, rerank=True)
    assert hits[0].chunk_id == 2


def test_reranking_works_on_more_candidates_and_keeps_only_the_limit() -> None:
    service, stub = service_with(FakeReranker())
    hits = service.search(QUESTION, 2, rerank=True)
    assert stub.limits == [20]
    assert len(hits) == 2


def test_the_retrieval_score_is_kept_next_to_the_reranker_score() -> None:
    service, _ = service_with(FakeReranker())
    hit = service.search(QUESTION, 3, rerank=True)[0]
    assert hit.score == 0.5
    assert hit.rerank_score is not None


def test_without_reranking_the_order_and_the_scores_are_untouched() -> None:
    service, stub = service_with(FakeReranker())
    hits = service.search(QUESTION, 3)
    assert [hit.chunk_id for hit in hits] == [1, 2, 3]
    assert all(hit.rerank_score is None for hit in hits)
    assert stub.limits == [3]


def test_reranking_without_a_reranker_is_refused() -> None:
    service, _ = service_with(None)
    with pytest.raises(ValueError):
        service.search(QUESTION, 3, rerank=True)
