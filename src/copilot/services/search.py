from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from copilot.providers.embeddings import EmbeddingProvider
from copilot.repositories.chunks import ChunkRepository


@dataclass(frozen=True)
class SearchHit:
    chunk_id: int
    source_path: str
    heading_path: str
    content: str
    score: float
    meta: dict[str, Any]


class SearchService:
    """Finds the chunks whose meaning is closest to a question."""

    def __init__(self, session: Session, provider: EmbeddingProvider) -> None:
        self.provider = provider
        self.chunks = ChunkRepository(session)

    def search(self, query: str, limit: int = 5, service: str | None = None) -> list[SearchHit]:
        if not query.strip():
            raise ValueError("the question must not be empty")
        vector = self.provider.embed_query(query)
        found = self.chunks.search_similar(vector, limit=limit, service=service)
        return [
            SearchHit(
                chunk_id=item.chunk.id,
                source_path=item.source_path,
                heading_path=item.chunk.heading_path,
                content=item.chunk.content,
                score=item.score,
                meta=item.chunk.meta,
            )
            for item in found
        ]
