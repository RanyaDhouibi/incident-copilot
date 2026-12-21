from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy.orm import Session

from copilot.providers.embeddings import EmbeddingProvider
from copilot.rag.fusion import reciprocal_rank_fusion
from copilot.rag.keywords import build_tsquery
from copilot.repositories.chunks import ChunkRepository, SimilarChunk

SEARCH_MODES = ("vector", "keyword", "hybrid")
CANDIDATES = 20  # how many chunks each search contributes to the fusion


@dataclass(frozen=True)
class SearchHit:
    chunk_id: int
    source_path: str
    heading_path: str
    content: str
    score: float
    meta: dict[str, Any]


class SearchService:
    """Finds the chunks that best answer a question."""

    def __init__(self, session: Session, provider: EmbeddingProvider) -> None:
        self.provider = provider
        self.chunks = ChunkRepository(session)

    def search(
        self, query: str, limit: int = 5, service: str | None = None, mode: str = "vector"
    ) -> list[SearchHit]:
        if not query.strip():
            raise ValueError("the question must not be empty")
        if mode not in SEARCH_MODES:
            raise ValueError(f"unknown search mode: {mode}")
        if mode == "keyword":
            found = self.chunks.search_keywords(build_tsquery(query), limit, service)
        elif mode == "hybrid":
            found = self.hybrid(query, limit, service)
        else:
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

    def hybrid(self, query: str, limit: int, service: str | None) -> list[SimilarChunk]:
        """Run both searches and merge their rankings. The score is the fusion score."""
        pool = max(limit, CANDIDATES)
        vector = self.provider.embed_query(query)
        by_meaning = self.chunks.search_similar(vector, limit=pool, service=service)
        by_words = self.chunks.search_keywords(build_tsquery(query), pool, service)

        by_id = {item.chunk.id: item for item in by_words}
        by_id.update({item.chunk.id: item for item in by_meaning})
        ranking = reciprocal_rank_fusion(
            [
                [item.chunk.id for item in by_meaning],
                [item.chunk.id for item in by_words],
            ]
        )
        return [replace(by_id[chunk_id], score=score) for chunk_id, score in ranking[:limit]]
