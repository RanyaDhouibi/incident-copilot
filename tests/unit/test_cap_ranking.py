from types import SimpleNamespace

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.repositories.chunks import SimilarChunk
from copilot.services.search import SearchService


def item(chunk_id: int, source: str) -> SimilarChunk:
    chunk = SimpleNamespace(id=chunk_id, heading_path=f"H{chunk_id}", content="", meta={})
    return SimilarChunk(chunk=chunk, source_path=source, score=0.5)  # type: ignore[arg-type]


class StubChunks:
    def __init__(self, found: list[SimilarChunk]) -> None:
        self.found = found
        self.limits: list[int] = []

    def search_similar(self, vector, limit=5, service=None, tsquery=None, doc_type=None):  # type: ignore[no-untyped-def]
        self.limits.append(limit)
        return self.found[:limit]


def service_with(found: list[SimilarChunk]) -> tuple[SearchService, StubChunks]:
    stub = StubChunks(found)
    service = SearchService(None, FakeEmbeddingProvider())  # type: ignore[arg-type]
    service.chunks = stub  # type: ignore[assignment]
    return service, stub


FOUND = [item(1, "a.md"), item(2, "a.md"), item(3, "b.md"), item(4, "c.md")]


def test_without_a_cap_nothing_changes() -> None:
    service, stub = service_with(FOUND)
    hits = service.search("question", 3)
    assert [hit.chunk_id for hit in hits] == [1, 2, 3]
    assert stub.limits == [3]


def test_a_cap_of_one_gives_a_hit_per_document() -> None:
    service, stub = service_with(FOUND)
    hits = service.search("question", 3, max_per_document=1)
    assert [hit.chunk_id for hit in hits] == [1, 3, 4]
    assert stub.limits == [20]  # more candidates are requested, then cut


def test_a_cap_below_one_is_refused() -> None:
    service, _ = service_with(FOUND)
    try:
        service.search("question", 3, max_per_document=0)
    except ValueError:
        return
    raise AssertionError("a cap of 0 must be refused")
