from types import SimpleNamespace

import pytest

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.repositories.chunks import SimilarChunk
from copilot.services.search import SearchService


def item(chunk_id: int) -> SimilarChunk:
    chunk = SimpleNamespace(id=chunk_id, heading_path=f"H{chunk_id}", content="", meta={})
    return SimilarChunk(chunk=chunk, source_path=f"s{chunk_id}.md", score=0.5)  # type: ignore[arg-type]


class StubChunks:
    """Retrieval order: 1, 2, 3, 4."""

    def search_similar(self, vector, limit=5, service=None, tsquery=None, doc_type=None):  # type: ignore[no-untyped-def]
        return [item(1), item(2), item(3), item(4)][:limit]


class FixedReranker:
    """Gives chunk 3 the best score, then 1, then 2, then 4: reranker order is 3, 1, 2, 4."""

    name = "fixed"

    def score(self, query: str, passages) -> list[float]:  # type: ignore[no-untyped-def]
        return [2.0, 1.0, 3.0, 0.0][: len(passages)]


def service() -> SearchService:
    built = SearchService(None, FakeEmbeddingProvider(), FixedReranker())  # type: ignore[arg-type]
    built.chunks = StubChunks()  # type: ignore[assignment]
    return built


def ids(hits) -> list[int]:  # type: ignore[no-untyped-def]
    return [hit.chunk_id for hit in hits]


def test_without_blend_the_reranker_has_the_last_word() -> None:
    assert ids(service().search("question", 4, rerank=True)) == [3, 1, 2, 4]


def test_with_blend_both_orders_vote_by_rank() -> None:
    # Retrieval 1,2,3,4 and reranker 3,1,2,4 give 1 (1st and 2nd), 3 (3rd and 1st), 2, 4.
    assert ids(service().search("question", 4, rerank=True, blend=True)) == [1, 3, 2, 4]


def test_blended_hits_still_carry_the_reranker_score() -> None:
    hits = service().search("question", 4, rerank=True, blend=True)
    assert all(hit.rerank_score is not None for hit in hits)


def test_blend_without_rerank_is_refused() -> None:
    with pytest.raises(ValueError):
        service().search("question", 4, blend=True)
