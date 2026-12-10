"""Every "I'm here" a reader sends (PRODUCT.md §7 "Data model", §12 "Data stores").

Kept to improve matching and for the §13 metrics. ``raw_text`` and ``footer_hint`` are what the
reader's device sent; they're deleted after 90 days (``bookapp maintenance purge-position-text``)
and the rest of the row stays. Server only: no API returns these.

No accounts yet (RUT-11 is deferred), so a request isn't tied to a reader.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    Text,
    func,
)
from sqlalchemy import false as sql_false
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class PositionInput(StrEnum):
    """How the reader said where they are (§7 "Resolving a position")."""

    PHOTO = "photo"  # text read off a page photo or screenshot, on the device
    PHRASE = "phrase"  # a few words typed from the page
    PAGE = "page"  # a print page number
    CHAPTER = "chapter"  # a chapter, plus start, middle or end


class PositionRequest(Base):
    __tablename__ = "position_requests"
    __table_args__ = (
        CheckConstraint("resolved_seq >= 1", name="resolved_seq_positive"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="confidence_is_a_share"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)  # "pr_7f3k9q2m4x"
    book_id: Mapped[str] = mapped_column(
        Text, ForeignKey("books.id", ondelete="CASCADE"), index=True
    )
    input: Mapped[PositionInput] = mapped_column(
        Enum(
            PositionInput,
            name="position_input",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda kinds: [kind.value for kind in kinds],
        )
    )
    # As sent: OCR text with its line breaks, the typed phrase, the page number, or the chapter
    # and point. NULL once purged.
    raw_text: Mapped[str | None] = mapped_column(Text)
    footer_hint: Mapped[str | None] = mapped_column(Text)  # a Kindle footer; NULL once purged
    # What was offered, best first: [{seq, first_seq, confidence, matched_words}]. Positions and
    # scores only, never book text.
    candidates: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    band: Mapped[str] = mapped_column(
        Enum(
            "high",
            "medium",
            "low",
            name="position_band",
            native_enum=False,
            create_constraint=True,
            length=16,
        )
    )
    # The best candidate's score: the share of the input's words that matched. NULL when nothing
    # matched, and for page and chapter input (a lookup, not a match).
    confidence: Mapped[float | None] = mapped_column(Float)
    # Set when the reader confirms a candidate (with progress, RUT-18). Locate never sets them.
    resolved_seq: Mapped[int | None] = mapped_column(Integer)
    confirmed: Mapped[bool] = mapped_column(Boolean, server_default=sql_false())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
