from types import SimpleNamespace

from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.repositories.chunks import SimilarChunk
from copilot.services.search import SearchService


def item(chunk_id: int, score: float = 0.5) -> SimilarChunk:
    chunk = SimpleNamespace(id=chunk_id, heading_path=f"H{chunk_id}", content="", meta={})
    return SimilarChunk(chunk=chunk, source_path=f"s{chunk_id}.md", score=score)  # type: ignore[arg-type]


class StubChunks:
    """A fake repository: one answer for the plain search, one for the restricted search."""

    def __init__(self, plain: list[SimilarChunk], restricted: list[SimilarChunk]) -> None:
        self.plain = plain
        self.restricted = restricted
        self.tsqueries: list[str | None] = []
        self.doc_types: list[str | None] = []

    def search_similar(
        self,
        vector: list[float],
        limit: int = 5,
        service: str | None = None,
        tsquery: str | None = None,
        doc_type: str | None = None,
    ) -> list[SimilarChunk]:
        self.tsqueries.append(tsquery)
        self.doc_types.append(doc_type)
        return self.restricted if tsquery else self.plain


def service_with(stub: StubChunks) -> SearchService:
    service = SearchService(None, FakeEmbeddingProvider())  # type: ignore[arg-type]
    service.chunks = stub  # type: ignore[assignment]
    return service


def test_without_a_code_the_result_is_the_plain_vector_search() -> None:
    stub = StubChunks(plain=[item(1), item(2), item(3)], restricted=[item(9)])
    hits = service_with(stub).search("what should I check first?", 3, mode="codes")
    assert [hit.chunk_id for hit in hits] == [1, 2, 3]
    assert stub.tsqueries == [None]  # the restricted search was never run


def test_chunks_that_contain_the_code_move_up() -> None:
    stub = StubChunks(plain=[item(1), item(2), item(3), item(4)], restricted=[item(4), item(3)])
    hits = service_with(stub).search("I see PAY-5034", 4, mode="codes")
    assert [hit.chunk_id for hit in hits] == [4, 3, 1, 2]


def test_a_chunk_without_the_code_is_not_excluded() -> None:
    stub = StubChunks(plain=[item(1), item(2)], restricted=[item(2)])
    hits = service_with(stub).search("I see PAY-5034", 5, mode="codes")
    assert {hit.chunk_id for hit in hits} == {1, 2}


def test_the_restricted_search_receives_the_codes_as_a_query() -> None:
    stub = StubChunks(plain=[item(1)], restricted=[item(1)])
    service_with(stub).search("PAY-5034 and AUTH-4012", 3, mode="codes")
    assert stub.tsqueries == [None, "'pay-5034' | 'auth-4012'"]


def test_the_score_stays_the_cosine_similarity() -> None:
    stub = StubChunks(plain=[item(1, 0.8)], restricted=[item(1, 0.8)])
    hits = service_with(stub).search("PAY-5034", 3, mode="codes")
    assert hits[0].score == 0.8


def test_the_document_type_reaches_both_searches() -> None:
    stub = StubChunks(plain=[item(1)], restricted=[item(1)])
    service_with(stub).search("PAY-5034", 3, mode="codes", doc_type="runbook")
    assert stub.doc_types == ["runbook", "runbook"]
