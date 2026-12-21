from types import SimpleNamespace
from typing import Any

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.rag.freshness import Release
from copilot.repositories.chunks import SimilarChunk
from copilot.services.search import SearchService

RELEASES = [Release("search-service", "5.0.0", "2026-03-12")]
STALE = {"doc_type": "runbook", "service": "search-service", "last_reviewed": "2025-06-18"}
FRESH = {"doc_type": "runbook", "service": "search-service", "last_reviewed": "2026-12-01"}
POSTMORTEM = {"doc_type": "postmortem", "service": "search-service"}


def item(chunk_id: int, meta: dict[str, Any]) -> SimilarChunk:
    chunk = SimpleNamespace(id=chunk_id, heading_path=f"H{chunk_id}", content="", meta=meta)
    return SimilarChunk(chunk=chunk, source_path=f"s{chunk_id}.md", score=0.5)  # type: ignore[arg-type]


class StubChunks:
    def __init__(self, found: list[SimilarChunk]) -> None:
        self.found = found
        self.release_calls = 0

    def search_similar(self, vector, limit=5, service=None, tsquery=None, doc_type=None):  # type: ignore[no-untyped-def]
        return self.found[:limit]

    def list_releases(self) -> list[Release]:
        self.release_calls += 1
        return RELEASES


def service_with(found: list[SimilarChunk]) -> tuple[SearchService, StubChunks]:
    stub = StubChunks(found)
    service = SearchService(None, FakeEmbeddingProvider())  # type: ignore[arg-type]
    service.chunks = stub  # type: ignore[assignment]
    return service, stub


def test_a_stale_runbook_chunk_carries_a_warning() -> None:
    service, _ = service_with([item(1, STALE)])
    hit = service.search("question", 3)[0]
    assert hit.warning is not None
    assert "v5.0.0" in hit.warning


def test_an_up_to_date_runbook_chunk_has_no_warning() -> None:
    service, _ = service_with([item(1, FRESH)])
    assert service.search("question", 3)[0].warning is None


def test_without_a_runbook_the_changelog_is_not_even_read() -> None:
    service, stub = service_with([item(1, POSTMORTEM)])
    hits = service.search("question", 3)
    assert hits[0].warning is None
    assert stub.release_calls == 0


def test_warnings_do_not_change_the_order() -> None:
    service, _ = service_with([item(1, STALE), item(2, POSTMORTEM), item(3, FRESH)])
    assert [hit.chunk_id for hit in service.search("question", 3)] == [1, 2, 3]


def test_the_changelog_is_read_once_per_search() -> None:
    service, stub = service_with([item(1, STALE), item(2, FRESH)])
    service.search("question", 3)
    assert stub.release_calls == 1
