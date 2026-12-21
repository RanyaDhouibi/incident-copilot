from dataclasses import dataclass, replace
from typing import Any, Literal, get_args

from sqlalchemy.orm import Session

from copilot.providers.embeddings import EmbeddingProvider
from copilot.rag.diversity import cap_per_document
from copilot.rag.freshness import stale_warning
from copilot.rag.fusion import reciprocal_rank_fusion
from copilot.rag.keywords import build_tsquery, extract_codes
from copilot.repositories.chunks import ChunkRepository, SimilarChunk

SearchMode = Literal["vector", "keyword", "hybrid", "codes"]
SEARCH_MODES = get_args(SearchMode)
# Chosen by the pre-registered rule of E5 (see data/eval/README.md).
DEFAULT_MODE: SearchMode = "codes"
CANDIDATES = 20  # how many chunks each search contributes to a fusion or a cap


@dataclass(frozen=True)
class SearchHit:
    chunk_id: int
    source_path: str
    heading_path: str
    content: str
    score: float
    meta: dict[str, Any]
    warning: str | None = None


class SearchService:
    """Finds the chunks that best answer a question."""

    def __init__(self, session: Session, provider: EmbeddingProvider) -> None:
        self.provider = provider
        self.chunks = ChunkRepository(session)

    def search(
        self,
        query: str,
        limit: int = 5,
        service: str | None = None,
        mode: str = DEFAULT_MODE,
        doc_type: str | None = None,
        max_per_document: int | None = None,
    ) -> list[SearchHit]:
        if not query.strip():
            raise ValueError("the question must not be empty")
        if mode not in SEARCH_MODES:
            raise ValueError(f"unknown search mode: {mode}")
        if max_per_document is not None and max_per_document < 1:
            raise ValueError("the cap per document must be at least 1")
        # With a cap, ask for more candidates: some will be dropped.
        wanted = limit if max_per_document is None else max(limit, CANDIDATES)
        if mode == "keyword":
            found = self.chunks.search_keywords(build_tsquery(query), wanted, service, doc_type)
        elif mode == "hybrid":
            found = self.hybrid(query, wanted, service, doc_type)
        elif mode == "codes":
            found = self.with_codes(query, wanted, service, doc_type)
        else:
            vector = self.provider.embed_query(query)
            found = self.chunks.search_similar(
                vector, limit=wanted, service=service, doc_type=doc_type
            )
        if max_per_document is not None:
            found = cap_per_document(found, lambda item: item.source_path, max_per_document)
            found = found[:limit]
        hits = [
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
        return self.with_warnings(hits)

    def with_warnings(self, hits: list[SearchHit]) -> list[SearchHit]:
        """Mark the runbook chunks that the changelog has overtaken. Order is unchanged."""
        if not any(hit.meta.get("doc_type") == "runbook" for hit in hits):
            return hits
        releases = self.chunks.list_releases()
        marked = []
        for hit in hits:
            warning = stale_warning(hit.meta, releases)
            marked.append(replace(hit, warning=warning.message if warning else None))
        return marked

    def hybrid(
        self, query: str, limit: int, service: str | None, doc_type: str | None = None
    ) -> list[SimilarChunk]:
        """Both searches merged by rank. Measured in E5, not adopted. The score is the fusion."""
        pool = max(limit, CANDIDATES)
        vector = self.provider.embed_query(query)
        by_meaning = self.chunks.search_similar(
            vector, limit=pool, service=service, doc_type=doc_type
        )
        by_words = self.chunks.search_keywords(build_tsquery(query), pool, service, doc_type)

        by_id = {item.chunk.id: item for item in by_words}
        by_id.update({item.chunk.id: item for item in by_meaning})
        ranking = reciprocal_rank_fusion(
            [
                [item.chunk.id for item in by_meaning],
                [item.chunk.id for item in by_words],
            ]
        )
        return [replace(by_id[chunk_id], score=score) for chunk_id, score in ranking[:limit]]

    def with_codes(
        self, query: str, limit: int, service: str | None, doc_type: str | None = None
    ) -> list[SimilarChunk]:
        """Vector search, with a boost for the chunks that contain an error code of the question.

        Two rankings by meaning are merged: one over all the chunks, one over the chunks that
        contain the code. Nothing is excluded. Without a code in the question, the result is
        exactly the vector search. The score stays the cosine similarity; only the order changes.
        """
        vector = self.provider.embed_query(query)
        codes = extract_codes(query)
        if not codes:
            return self.chunks.search_similar(
                vector, limit=limit, service=service, doc_type=doc_type
            )

        pool = max(limit, CANDIDATES)
        everywhere = self.chunks.search_similar(
            vector, limit=pool, service=service, doc_type=doc_type
        )
        with_code = self.chunks.search_similar(
            vector,
            limit=pool,
            service=service,
            tsquery=build_tsquery(" ".join(codes)),
            doc_type=doc_type,
        )
        by_id = {item.chunk.id: item for item in with_code}
        by_id.update({item.chunk.id: item for item in everywhere})
        ranking = reciprocal_rank_fusion(
            [
                [item.chunk.id for item in everywhere],
                [item.chunk.id for item in with_code],
            ]
        )
        return [by_id[chunk_id] for chunk_id, _ in ranking[:limit]]
