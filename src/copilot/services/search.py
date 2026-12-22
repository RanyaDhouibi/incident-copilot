from dataclasses import dataclass, replace
from typing import Any, Literal, get_args

from sqlalchemy.orm import Session

from copilot.providers.embeddings import EmbeddingProvider
from copilot.providers.rerankers import Reranker
from copilot.rag.diversity import cap_per_document
from copilot.rag.embedding_text import embedding_text
from copilot.rag.entities import extract_services
from copilot.rag.freshness import stale_warning
from copilot.rag.fusion import reciprocal_rank_fusion
from copilot.rag.keywords import build_tsquery, extract_codes
from copilot.repositories.chunks import ChunkRepository, SimilarChunk

SearchMode = Literal["vector", "keyword", "hybrid", "codes", "entities"]
SEARCH_MODES = get_args(SearchMode)
# Chosen by the pre-registered rule of E5 (see data/eval/README.md).
DEFAULT_MODE: SearchMode = "codes"
CANDIDATES = 20  # how many chunks a fusion, a cap or a reranking works on


@dataclass(frozen=True)
class SearchHit:
    chunk_id: int
    source_path: str
    heading_path: str
    content: str
    score: float
    meta: dict[str, Any]
    warning: str | None = None
    rerank_score: float | None = None


class SearchService:
    """Finds the chunks that best answer a question."""

    def __init__(
        self, session: Session, provider: EmbeddingProvider, reranker: Reranker | None = None
    ) -> None:
        self.provider = provider
        self.chunks = ChunkRepository(session)
        self.reranker = reranker

    def search(
        self,
        query: str,
        limit: int = 5,
        service: str | None = None,
        mode: str = DEFAULT_MODE,
        doc_type: str | None = None,
        max_per_document: int | None = None,
        rerank: bool = False,
        blend: bool = False,
    ) -> list[SearchHit]:
        if not query.strip():
            raise ValueError("the question must not be empty")
        if mode not in SEARCH_MODES:
            raise ValueError(f"unknown search mode: {mode}")
        if max_per_document is not None and max_per_document < 1:
            raise ValueError("the cap per document must be at least 1")
        if rerank and self.reranker is None:
            raise ValueError("no reranker is configured")
        if blend and not rerank:
            raise ValueError("blend only makes sense together with rerank")
        # A cap or a reranking works on more candidates than the final answer.
        needs_pool = rerank or max_per_document is not None
        wanted = max(limit, CANDIDATES) if needs_pool else limit
        if mode == "keyword":
            found = self.chunks.search_keywords(build_tsquery(query), wanted, service, doc_type)
        elif mode == "hybrid":
            found = self.hybrid(query, wanted, service, doc_type)
        elif mode == "codes":
            found = self.with_codes(query, wanted, service, doc_type)
        elif mode == "entities":
            found = self.with_entities(query, wanted, service, doc_type)
        else:
            vector = self.provider.embed_query(query)
            found = self.chunks.search_similar(
                vector, limit=wanted, service=service, doc_type=doc_type
            )
        if max_per_document is not None:
            found = cap_per_document(found, lambda item: item.source_path, max_per_document)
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
        if rerank:
            hits = self.rerank_hits(query, hits, blend)
        return self.with_warnings(hits[:limit])

    def rerank_hits(
        self, query: str, hits: list[SearchHit], blend: bool = False
    ) -> list[SearchHit]:
        """Order the candidates by what a cross-encoder thinks of each (question, chunk) pair.

        The retrieval score is kept; the reranker's score is added next to it.
        """
        assert self.reranker is not None
        passages = [embedding_text(hit.heading_path, hit.content, hit.meta) for hit in hits]
        scores = self.reranker.score(query, passages)
        ranked = sorted(zip(hits, scores, strict=True), key=lambda pair: -pair[1])
        reranked = [replace(hit, rerank_score=score) for hit, score in ranked]
        if not blend:
            return reranked
        # Blend: the retrieval order and the reranker order vote, by rank.
        ranking = reciprocal_rank_fusion(
            [[hit.chunk_id for hit in hits], [hit.chunk_id for hit in reranked]]
        )
        by_id = {hit.chunk_id: hit for hit in reranked}
        return [by_id[chunk_id] for chunk_id, _ in ranking]

    def score_hits(self, query: str, hits: list[SearchHit]) -> list[SearchHit]:
        """Add the reranker's score to each hit, without changing the order."""
        if self.reranker is None:
            raise ValueError("no reranker is configured")
        passages = [embedding_text(hit.heading_path, hit.content, hit.meta) for hit in hits]
        scores = self.reranker.score(query, passages)
        return [replace(hit, rerank_score=score) for hit, score in zip(hits, scores, strict=True)]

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

    def with_entities(
        self, query: str, limit: int, service: str | None, doc_type: str | None = None
    ) -> list[SimilarChunk]:
        """Like `with_codes`, and also favour the chunks of the one service the question names.

        A question that names two services, or that already has a service filter, gets no
        service boost. Without a code or a service, this is exactly the vector search.
        """
        vector = self.provider.embed_query(query)
        codes = extract_codes(query)
        named = [] if service is not None else extract_services(query, self.chunks.list_services())
        if not codes and len(named) != 1:
            return self.chunks.search_similar(
                vector, limit=limit, service=service, doc_type=doc_type
            )

        pool = max(limit, CANDIDATES)
        rankings = [
            self.chunks.search_similar(vector, limit=pool, service=service, doc_type=doc_type)
        ]
        if codes:
            rankings.append(
                self.chunks.search_similar(
                    vector,
                    limit=pool,
                    service=service,
                    tsquery=build_tsquery(" ".join(codes)),
                    doc_type=doc_type,
                )
            )
        if len(named) == 1:
            rankings.append(
                self.chunks.search_similar(vector, limit=pool, service=named[0], doc_type=doc_type)
            )
        by_id: dict[int, SimilarChunk] = {}
        for found in reversed(rankings):
            by_id.update({item.chunk.id: item for item in found})
        ranking = reciprocal_rank_fusion([[item.chunk.id for item in r] for r in rankings])
        return [by_id[chunk_id] for chunk_id, _ in ranking[:limit]]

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
