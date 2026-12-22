from types import SimpleNamespace

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.repositories.chunks import SimilarChunk
from copilot.services.search import SearchService


def item(chunk_id: int) -> SimilarChunk:
    chunk = SimpleNamespace(id=chunk_id, heading_path=f"H{chunk_id}", content="", meta={})
    return SimilarChunk(chunk=chunk, source_path=f"s{chunk_id}.md", score=0.5)  # type: ignore[arg-type]


class StubChunks:
    def __init__(self) -> None:
        self.calls: list[tuple[str | None, str | None]] = []
        self.service_calls = 0

    def list_services(self) -> list[str]:
        self.service_calls += 1
        return ["payments-api", "payments-worker"]

    def search_similar(self, vector, limit=5, service=None, tsquery=None, doc_type=None):  # type: ignore[no-untyped-def]
        self.calls.append((service, tsquery))
        if tsquery:
            return [item(2)]
        if service == "payments-api":
            return [item(4), item(3)]
        return [item(1), item(2), item(3), item(4)]


def service_with() -> tuple[SearchService, StubChunks]:
    stub = StubChunks()
    built = SearchService(None, FakeEmbeddingProvider())  # type: ignore[arg-type]
    built.chunks = stub  # type: ignore[assignment]
    return built, stub


def ids(hits) -> list[int]:  # type: ignore[no-untyped-def]
    return [hit.chunk_id for hit in hits]


def test_without_a_service_or_a_code_it_is_the_plain_search() -> None:
    service, stub = service_with()
    assert ids(service.search("what should I check first?", 4, mode="entities")) == [1, 2, 3, 4]
    assert stub.calls == [(None, None)]


def test_the_chunks_of_the_named_service_move_up() -> None:
    service, stub = service_with()
    hits = service.search("payments-api returns 5xx", 4, mode="entities")
    assert ids(hits) == [4, 3, 1, 2]
    assert stub.calls == [(None, None), ("payments-api", None)]


def test_two_named_services_give_no_boost() -> None:
    service, stub = service_with()
    service.search("payments-worker versus payments-api", 4, mode="entities")
    assert stub.calls == [(None, None)]


def test_an_explicit_service_filter_replaces_the_boost() -> None:
    service, stub = service_with()
    service.search("payments-api returns 5xx", 4, service="orders-api", mode="entities")
    assert stub.calls == [("orders-api", None)]
    assert stub.service_calls == 0


def test_a_code_and_a_service_make_three_searches() -> None:
    service, stub = service_with()
    service.search("PAY-5034 on payments-api", 4, mode="entities")
    assert stub.calls == [(None, None), (None, "'pay-5034'"), ("payments-api", None)]
