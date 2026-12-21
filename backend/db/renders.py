"""Styles and renders (PRODUCT.md §9 "Data model", §12 "Data stores").

A render row is also its own job: ``queued`` rows are the render queue, claimed by workers with
``FOR UPDATE SKIP LOCKED`` (§12 "Job queue"). There's one row per ``render_key``, so identical
requests share one render, whether it's finished or still in the queue.

There are no accounts yet (RUT-11 is deferred), so renders aren't tied to a user.
"""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class Style(Base):
    """An art style (§9 "Styles"): a preset, seeded by a migration, or one a reader described
    (``owner_id``), who alone can use it. ``pipeline.styles`` decides who sees what."""

    __tablename__ = "styles"
    __table_args__ = (
        CheckConstraint("version >= 1", name="version_positive"),
        CheckConstraint("(owner_id IS NULL) = (sort_order IS NOT NULL)", name="presets_are_sorted"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)  # "st_anime"
    owner_id: Mapped[str | None] = mapped_column(  # none for a preset
        Text, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(Text)
    # A preset's never leaves the server. A reader's own is the description they wrote.
    prompt: Mapped[str] = mapped_column(Text)
    # Part of the render key: bump it when the prompt changes, so old renders aren't reused.
    version: Mapped[int] = mapped_column(Integer)
    sort_order: Mapped[int | None] = mapped_column(Integer)  # presets only
    # Keys in the images bucket, set by ``bookapp styles publish-previews``.
    preview_keys: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RenderStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class Render(Base):
    __tablename__ = "renders"
    __table_args__ = (
        CheckConstraint("cutoff_seq >= 1", name="cutoff_seq_positive"),
        CheckConstraint("variant >= 0", name="variant_not_negative"),
        CheckConstraint("attempts >= 0", name="attempts_not_negative"),
        # Object keys only: a host path would break the move to a bucket (§12).
        CheckConstraint("left(image_key, 1) <> '/'", name="image_key_is_relative"),
        CheckConstraint("(status = 'done') = (image_key IS NOT NULL)", name="done_has_image"),
        # Workers claim the oldest queued render first.
        Index("ix_renders_status_created_at", "status", "created_at"),
        # Regenerate looks up the variants of one moment.
        Index("ix_renders_moment", "book_id", "cutoff_seq", "style_id"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)  # "rn_9q2m4x7f3k"
    render_key: Mapped[str] = mapped_column(Text, unique=True)  # pipeline.render.render_key

    # What to draw.
    book_id: Mapped[str] = mapped_column(Text, ForeignKey("books.id", ondelete="CASCADE"))
    cutoff_seq: Mapped[int] = mapped_column(Integer)
    style_id: Mapped[str] = mapped_column(Text, ForeignKey("styles.id"))
    style_version: Mapped[int] = mapped_column(Integer)
    tweak: Mapped[str | None] = mapped_column(Text)  # normalized (pipeline.render.normalize_tweak)
    variant: Mapped[int] = mapped_column(Integer)

    status: Mapped[RenderStatus] = mapped_column(
        Enum(
            RenderStatus,
            name="render_status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda kinds: [kind.value for kind in kinds],
        )
    )
    image_key: Mapped[str | None] = mapped_column(Text)  # key in the images bucket, once done

    # Server only: never returned by the API (§9, §12 licensing boundary).
    drawn_seq: Mapped[int | None] = mapped_column(Integer)
    image_prompt: Mapped[str | None] = mapped_column(Text)
    prompt_model: Mapped[str | None] = mapped_column(Text)  # "provider/model@version"
    image_model: Mapped[str | None] = mapped_column(Text)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), server_default="0")
    error: Mapped[str | None] = mapped_column(Text)  # why it failed; logs and debugging only

    # Queue bookkeeping.
    attempts: Mapped[int] = mapped_column(Integer, server_default="0")
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
