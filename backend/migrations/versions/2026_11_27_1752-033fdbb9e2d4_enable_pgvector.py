"""enable pgvector

Revision ID: 033fdbb9e2d4
Revises:
Create Date: 2026-11-27 17:52:00

Beats store their embeddings as pgvector half-precision vectors (PRODUCT.md §12), so every
database needs the extension before any table that uses it.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "033fdbb9e2d4"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    op.execute("DROP EXTENSION IF EXISTS vector")
