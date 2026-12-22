"""add diagnostics to answers

Revision ID: b7d2f4a6c8e1
Revises: a1f5c3d9e7b2
Create Date: 2026-12-22 19:40:00

The `answers` table was created in E1 for the answers of E7. An answer now also records why
there is no answer (weak evidence, or the model found nothing), whether its citations were
verified, the model that wrote it and the best reranker score. The existing `citations`
column keeps the sources given to the model, each with a flag saying if the answer cited it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7d2f4a6c8e1"
down_revision: str | None = "a1f5c3d9e7b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("answers", sa.Column("reason", sa.String(length=20), nullable=True))
    op.add_column(
        "answers",
        sa.Column("verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )
    op.add_column("answers", sa.Column("model", sa.String(length=100), nullable=True))
    op.add_column("answers", sa.Column("best_score", sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column("answers", "best_score")
    op.drop_column("answers", "model")
    op.drop_column("answers", "verified")
    op.drop_column("answers", "reason")
