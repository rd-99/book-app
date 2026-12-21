"""custom styles and book style

Revision ID: 611495870d35
Revises: b748ee75560f
Create Date: 2026-12-21 21:28:56.156144
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "611495870d35"
down_revision: str | Sequence[str] | None = "b748ee75560f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The styles so far are the eight presets: no owner, and already sorted.
    op.add_column("styles", sa.Column("owner_id", sa.Text(), nullable=True))
    op.add_column(
        "styles",
        sa.Column("preview_keys", sa.ARRAY(sa.Text()), server_default="{}", nullable=False),
    )
    op.add_column(
        "styles",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.alter_column("styles", "sort_order", existing_type=sa.INTEGER(), nullable=True)
    op.create_index(op.f("ix_styles_owner_id"), "styles", ["owner_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_styles_owner_id_users"),
        "styles",
        "users",
        ["owner_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.add_column("user_books", sa.Column("style_id", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_user_books_style_id_styles"),
        "user_books",
        "styles",
        ["style_id"],
        ["id"],
        ondelete="SET NULL",
    )
    # Autogenerate doesn't see check constraints.
    op.create_check_constraint(
        op.f("ck_styles_presets_are_sorted"),
        "styles",
        "(owner_id IS NULL) = (sort_order IS NOT NULL)",
    )


def downgrade() -> None:
    # Only presets fit the old table, so readers' own styles go, with the renders drawn in them.
    # Those renders' images are left in storage.
    op.drop_constraint(op.f("ck_styles_presets_are_sorted"), "styles", type_="check")
    op.execute(
        "DELETE FROM renders USING styles "
        "WHERE styles.id = renders.style_id AND styles.owner_id IS NOT NULL"
    )
    op.drop_constraint(op.f("fk_user_books_style_id_styles"), "user_books", type_="foreignkey")
    op.drop_column("user_books", "style_id")
    op.execute("DELETE FROM styles WHERE owner_id IS NOT NULL")
    op.drop_constraint(op.f("fk_styles_owner_id_users"), "styles", type_="foreignkey")
    op.drop_index(op.f("ix_styles_owner_id"), table_name="styles")
    op.alter_column("styles", "sort_order", existing_type=sa.INTEGER(), nullable=False)
    op.drop_column("styles", "created_at")
    op.drop_column("styles", "preview_keys")
    op.drop_column("styles", "owner_id")
