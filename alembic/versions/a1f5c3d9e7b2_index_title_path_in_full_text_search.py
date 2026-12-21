"""index the title path in full text search

Revision ID: a1f5c3d9e7b2
Revises: 0c8eb37b886f
Create Date: 2026-12-21 17:10:00

The generated column `tsv` covered `content` only. Error codes often appear in the title
of a section ("Symptom: PAY-5034 Cardlink timeouts"), not in its text, so the title path
is now indexed too. PostgreSQL 16 cannot change the expression of a generated column:
the column and its index are dropped and created again.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a1f5c3d9e7b2"
down_revision: str | None = "0c8eb37b886f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def recreate_tsv(expression: str) -> None:
    op.drop_index("ix_chunks_tsv", table_name="chunks", postgresql_using="gin")
    op.drop_column("chunks", "tsv")
    op.add_column(
        "chunks",
        sa.Column(
            "tsv",
            postgresql.TSVECTOR(),
            sa.Computed(expression, persisted=True),
            nullable=True,
        ),
    )
    op.create_index("ix_chunks_tsv", "chunks", ["tsv"], unique=False, postgresql_using="gin")


def upgrade() -> None:
    recreate_tsv("to_tsvector('english', heading_path || ' ' || content)")


def downgrade() -> None:
    recreate_tsv("to_tsvector('english', content)")
