from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, literal_column, select, text, update
from sqlalchemy.orm import Session

from copilot.db.models import Chunk, Document, DocumentVersion
from copilot.rag.freshness import Release


@dataclass(frozen=True)
class NewChunk:
    """Un chunk avant son enregistrement (produit par le découpage de E2)."""

    heading_path: str
    content: str
    position: int
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SimilarChunk:
    """A chunk found by vector search, with the document it comes from."""

    chunk: Chunk
    source_path: str
    score: float


class ChunkRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add_many(self, version_id: int, chunks: list[NewChunk]) -> list[Chunk]:
        rows = [
            Chunk(
                version_id=version_id,
                heading_path=chunk.heading_path,
                content=chunk.content,
                position=chunk.position,
                meta=chunk.meta,
            )
            for chunk in chunks
        ]
        self.session.add_all(rows)
        self.session.flush()
        return rows

    def list_by_version(self, version_id: int) -> list[Chunk]:
        statement = select(Chunk).where(Chunk.version_id == version_id).order_by(Chunk.position)
        return list(self.session.scalars(statement))

    def list_unembedded(self, limit: int) -> list[Chunk]:
        """Chunks of current versions that still have no embedding."""
        statement = (
            select(Chunk)
            .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
            .where(DocumentVersion.is_current.is_(True), Chunk.embedding.is_(None))
            .order_by(Chunk.id)
            .limit(limit)
        )
        return list(self.session.scalars(statement))

    def search_keywords(
        self,
        tsquery: str,
        limit: int = 5,
        service: str | None = None,
        doc_type: str | None = None,
    ) -> list[SimilarChunk]:
        """The chunks that contain the words of a full text query, among current versions.

        The title path is indexed with the content. The score is PostgreSQL's cover density
        rank: it orders the results, but it cannot be compared with a cosine similarity.
        """
        if not tsquery:
            return []
        query = func.to_tsquery(literal_column("'english'"), tsquery)
        rank = func.ts_rank_cd(Chunk.tsv, query)
        statement = (
            select(Chunk, Document.source_path, rank.label("rank"))
            .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
            .join(Document, DocumentVersion.document_id == Document.id)
            .where(DocumentVersion.is_current.is_(True), Chunk.tsv.op("@@")(query))
            .order_by(rank.desc(), Chunk.id)
            .limit(limit)
        )
        if service is not None:
            statement = statement.where(Chunk.meta.contains({"service": service}))
        if doc_type is not None:
            statement = statement.where(Chunk.meta.contains({"doc_type": doc_type}))
        return [
            SimilarChunk(chunk=chunk, source_path=source_path, score=float(score))
            for chunk, source_path, score in self.session.execute(statement)
        ]

    def list_releases(self) -> list[Release]:
        """The release changelog entries of the current versions, oldest first."""
        statement = (
            select(Chunk.meta)
            .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
            .where(
                DocumentVersion.is_current.is_(True),
                Chunk.meta.contains({"doc_type": "changelog"}),
            )
        )
        needed = {"service", "version", "release_date"}
        releases = [
            Release(
                service=meta["service"],
                version=meta["version"],
                release_date=meta["release_date"],
            )
            for meta in self.session.scalars(statement)
            if needed <= meta.keys()
        ]
        return sorted(releases, key=lambda r: (r.release_date, r.service, r.version))

    def list_services(self) -> list[str]:
        """The services named in the metadata of the current chunks."""
        service = Chunk.meta["service"].astext
        statement = (
            select(service)
            .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
            .where(DocumentVersion.is_current.is_(True), service.is_not(None))
        )
        return sorted(set(self.session.scalars(statement)))

    def clear_embeddings(self) -> int:
        """Forget every stored embedding, so that they are all computed again."""
        statement = update(Chunk).where(Chunk.embedding.is_not(None)).values(embedding=None)
        return self.session.execute(statement).rowcount

    def search_similar(
        self,
        query_vector: list[float],
        limit: int = 5,
        service: str | None = None,
        tsquery: str | None = None,
        doc_type: str | None = None,
    ) -> list[SimilarChunk]:
        """The chunks closest to a vector, among current versions only.

        The score is the cosine similarity: 1 for identical directions, 0 for unrelated.
        """
        # The HNSW index is approximate and the filters apply after its scan: without this,
        # a filtered search can return fewer results than asked. Keep scanning until enough.
        self.session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
        distance = Chunk.embedding.cosine_distance(query_vector)
        statement = (
            select(Chunk, Document.source_path, distance.label("distance"))
            .join(DocumentVersion, Chunk.version_id == DocumentVersion.id)
            .join(Document, DocumentVersion.document_id == Document.id)
            .where(DocumentVersion.is_current.is_(True), Chunk.embedding.is_not(None))
            .order_by(distance)
            .limit(limit)
        )
        if service is not None:
            statement = statement.where(Chunk.meta.contains({"service": service}))
        if doc_type is not None:
            statement = statement.where(Chunk.meta.contains({"doc_type": doc_type}))
        if tsquery:  # keep only the chunks that contain these words, still ranked by meaning
            statement = statement.where(
                Chunk.tsv.op("@@")(func.to_tsquery(literal_column("'english'"), tsquery))
            )
        return [
            SimilarChunk(chunk=chunk, source_path=source_path, score=1.0 - float(dist))
            for chunk, source_path, dist in self.session.execute(statement)
        ]
