"""store 768-dimension embeddings

Revision ID: d4b7e2a9c1f6
Revises: c3e8a1f5b9d4
Create Date: 2026-12-24 16:00:00

E16, a larger embedding model. Vectors of two models cannot be compared, so the old ones are
dropped: run `python -m copilot.cli index` after this migration (or its downgrade).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "d4b7e2a9c1f6"
down_revision: str | None = "c3e8a1f5b9d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def resize(dimension: int) -> None:
    op.drop_index("ix_chunks_embedding_hnsw", table_name="chunks")
    op.execute(f"ALTER TABLE chunks ALTER COLUMN embedding TYPE vector({dimension}) USING NULL")
    op.create_index(
        "ix_chunks_embedding_hnsw",
        "chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_with={"m": 16, "ef_construction": 64},
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )


def upgrade() -> None:
    resize(768)


def downgrade() -> None:
    resize(384)
