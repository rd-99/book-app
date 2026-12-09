"""styles and renders

Style with the 8 preset styles from PRODUCT.md §9, and Render, which is also the render queue
(§12). Seeded rows are data: change a preset's prompt in a new migration that bumps its version.

Revision ID: 164efa38313e
Revises: 1e98d93b6807
Create Date: 2026-12-09 10:26:23.417062
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "164efa38313e"
down_revision: str | Sequence[str] | None = "1e98d93b6807"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (id, name, prompt). Kept here, not imported from app code, so this migration never changes.
PRESET_STYLES = [
    (
        "st_romance_cover",
        "Romance cover",
        "Romance novel cover art: soft, glowing light, warm skin tones, painterly detail, "
        "an intimate and emotional mood.",
    ),
    (
        "st_anime",
        "Anime",
        "Modern anime illustration: clean line art, cel shading, expressive eyes, vivid colors "
        "and a detailed painted background.",
    ),
    (
        "st_watercolor",
        "Watercolor",
        "Watercolor painting: loose, translucent washes, soft bleeding edges, visible paper "
        "texture and a light, airy palette.",
    ),
    (
        "st_oil_painting",
        "Oil painting",
        "Classical oil painting: rich, layered color, visible brushstrokes, dramatic "
        "chiaroscuro lighting and a canvas texture.",
    ),
    (
        "st_cinematic",
        "Cinematic",
        "Photorealistic film still: shot on a cinema camera, natural skin texture, shallow "
        "depth of field, motivated lighting and a subtle color grade.",
    ),
    (
        "st_comic_ink",
        "Comic / ink",
        "Comic book art: bold ink outlines, crosshatching, flat colors with halftone shading "
        "and dynamic composition.",
    ),
    (
        "st_dark_fantasy",
        "Dark fantasy",
        "Dark fantasy illustration: moody, desaturated palette, dramatic rim light, mist and "
        "deep shadows, intricate detail.",
    ),
    (
        "st_cozy_storybook",
        "Cozy storybook",
        "Cozy storybook illustration: gentle gouache textures, rounded shapes, warm lamplight "
        "and a soft, inviting palette.",
    ),
]


def upgrade() -> None:
    op.create_table(
        "styles",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.CheckConstraint("version >= 1", name=op.f("ck_styles_version_positive")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_styles")),
    )
    styles = sa.table(
        "styles",
        sa.column("id", sa.Text),
        sa.column("name", sa.Text),
        sa.column("prompt", sa.Text),
        sa.column("version", sa.Integer),
        sa.column("sort_order", sa.Integer),
    )
    op.bulk_insert(
        styles,
        [
            {"id": id_, "name": name, "prompt": prompt, "version": 1, "sort_order": order}
            for order, (id_, name, prompt) in enumerate(PRESET_STYLES, 1)
        ],
    )
    op.create_table(
        "renders",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("render_key", sa.Text(), nullable=False),
        sa.Column("book_id", sa.Text(), nullable=False),
        sa.Column("cutoff_seq", sa.Integer(), nullable=False),
        sa.Column("style_id", sa.Text(), nullable=False),
        sa.Column("style_version", sa.Integer(), nullable=False),
        sa.Column("tweak", sa.Text(), nullable=True),
        sa.Column("variant", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "queued",
                "running",
                "done",
                "failed",
                name="render_status",
                native_enum=False,
                create_constraint=True,
                length=16,
            ),
            nullable=False,
        ),
        sa.Column("image_key", sa.Text(), nullable=True),
        sa.Column("drawn_seq", sa.Integer(), nullable=True),
        sa.Column("image_prompt", sa.Text(), nullable=True),
        sa.Column("prompt_model", sa.Text(), nullable=True),
        sa.Column("image_model", sa.Text(), nullable=True),
        sa.Column(
            "cost_usd", sa.Numeric(precision=12, scale=6), server_default="0", nullable=False
        ),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status = 'done') = (image_key IS NOT NULL)", name=op.f("ck_renders_done_has_image")
        ),
        sa.CheckConstraint(
            "left(image_key, 1) <> '/'", name=op.f("ck_renders_image_key_is_relative")
        ),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_renders_attempts_not_negative")),
        sa.CheckConstraint("cutoff_seq >= 1", name=op.f("ck_renders_cutoff_seq_positive")),
        sa.CheckConstraint("variant >= 0", name=op.f("ck_renders_variant_not_negative")),
        sa.ForeignKeyConstraint(
            ["book_id"], ["books.id"], name=op.f("fk_renders_book_id_books"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["style_id"], ["styles.id"], name=op.f("fk_renders_style_id_styles")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_renders")),
        sa.UniqueConstraint("render_key", name=op.f("uq_renders_render_key")),
    )
    op.create_index(
        "ix_renders_moment", "renders", ["book_id", "cutoff_seq", "style_id"], unique=False
    )
    op.create_index(
        "ix_renders_status_created_at", "renders", ["status", "created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_renders_status_created_at", table_name="renders")
    op.drop_index("ix_renders_moment", table_name="renders")
    op.drop_table("renders")
    op.drop_table("styles")
