from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from copilot.db.models import Chunk


@dataclass(frozen=True)
class NewChunk:
    """Un chunk avant son enregistrement (produit par le découpage de E2)."""

    heading_path: str
    content: str
    position: int
    meta: dict[str, Any] = field(default_factory=dict)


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
