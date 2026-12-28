"""moments

Revision ID: 8e7b473676e6
Revises: e5f69c586373
Create Date: 2026-12-28 19:59:55.300912
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8e7b473676e6"
down_revision: str | Sequence[str] | None = "e5f69c586373"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "moments",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("book_id", sa.Text(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("favorite", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("shown_render_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("seq >= 1", name=op.f("ck_moments_seq_positive")),
        sa.ForeignKeyConstraint(
            ["book_id"], ["books.id"], name=op.f("fk_moments_book_id_books"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["shown_render_id"],
            ["renders.id"],
            name=op.f("fk_moments_shown_render_id_renders"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_moments_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_moments")),
        sa.UniqueConstraint(
            "user_id", "book_id", "seq", name=op.f("uq_moments_user_id_book_id_seq")
        ),
    )
    op.create_index(op.f("ix_moments_book_id"), "moments", ["book_id"], unique=False)
    op.create_index(
        op.f("ix_moments_shown_render_id"), "moments", ["shown_render_id"], unique=False
    )
    op.create_table(
        "moment_renders",
        sa.Column("moment_id", sa.Text(), nullable=False),
        sa.Column("render_id", sa.Text(), nullable=False),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["moment_id"],
            ["moments.id"],
            name=op.f("fk_moment_renders_moment_id_moments"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["render_id"],
            ["renders.id"],
            name=op.f("fk_moment_renders_render_id_renders"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("moment_id", "render_id", name=op.f("pk_moment_renders")),
    )
    op.create_index(
        op.f("ix_moment_renders_render_id"), "moment_renders", ["render_id"], unique=False
    )
    # Who asked for the images so far wasn't kept, but there's only been one reader: they're all
    # theirs, but for any made from someone else's book or style.
    op.execute(
        """
        INSERT INTO moments (id, user_id, book_id, seq, created_at)
        SELECT 'mo_' || substr(md5(random()::text || book_id || cutoff_seq), 1, 10),
               'us_local', book_id, cutoff_seq, min(renders.created_at)
        FROM renders
        JOIN books ON books.id = renders.book_id
        JOIN styles ON styles.id = renders.style_id
        WHERE COALESCE(books.owner_id, 'us_local') = 'us_local'
          AND COALESCE(styles.owner_id, 'us_local') = 'us_local'
        GROUP BY book_id, cutoff_seq
        """
    )
    op.execute(
        """
        INSERT INTO moment_renders (moment_id, render_id, requested_at)
        SELECT moments.id, renders.id, renders.created_at
        FROM renders
        JOIN styles ON styles.id = renders.style_id
        JOIN moments ON moments.book_id = renders.book_id AND moments.seq = renders.cutoff_seq
        WHERE COALESCE(styles.owner_id, 'us_local') = 'us_local'
        """
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_moment_renders_render_id"), table_name="moment_renders")
    op.drop_table("moment_renders")
    op.drop_index(op.f("ix_moments_shown_render_id"), table_name="moments")
    op.drop_index(op.f("ix_moments_book_id"), table_name="moments")
    op.drop_table("moments")
