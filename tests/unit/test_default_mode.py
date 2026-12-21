from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from copilot.api.v1.search import SearchRequest
from copilot.providers.embeddings import FakeEmbeddingProvider
from copilot.repositories.chunks import SimilarChunk
from copilot.services.search import DEFAULT_MODE, SEARCH_MODES, SearchService


class StubChunks:
    def __init__(self) -> None:
        self.tsqueries: list[str | None] = []

    def search_similar(self, vector, limit=5, service=None, tsquery=None, doc_type=None):  # type: ignore[no-untyped-def]
        self.tsqueries.append(tsquery)
        chunk = SimpleNamespace(id=1, heading_path="H", content="", meta={})
        return [SimilarChunk(chunk=chunk, source_path="s.md", score=0.5)]  # type: ignore[arg-type]


def test_the_default_mode_is_the_one_chosen_by_the_evaluation() -> None:
    assert DEFAULT_MODE == "codes"
    assert DEFAULT_MODE in SEARCH_MODES


def test_a_search_without_a_mode_uses_the_code_aware_search() -> None:
    stub = StubChunks()
    service = SearchService(None, FakeEmbeddingProvider())  # type: ignore[arg-type]
    service.chunks = stub  # type: ignore[assignment]
    service.search("I see PAY-5034", 3)
    assert stub.tsqueries == [None, "'pay-5034'"]


def test_the_api_request_defaults_to_that_mode() -> None:
    assert SearchRequest(query="what happened?").mode == DEFAULT_MODE


def test_the_api_refuses_an_unknown_mode() -> None:
    with pytest.raises(ValidationError):
        SearchRequest(query="what happened?", mode="magic")  # type: ignore[arg-type]
