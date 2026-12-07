"""The catalog: books and their parsed text (PRODUCT.md §7 "Data model").

Chapter, paragraph and page IDs come from the parser (``c12``, ``c12.p034``) and are unique
within a book, so every child table is keyed by ``(book_id, id)``. Text stays in Postgres: no
API returns it (§12, licensing boundary).
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from db.base import Base


class BookStatus(StrEnum):
    # The simple path (PRODUCT.md §8) has no canon, so ingestion writes READY straight away.
    # PROCESSING and FAILED are kept for when canon extraction comes back (DEFERRED.md §8).
    PROCESSING = "processing"  # parsed; canon not ready yet, so hidden from catalog search
    READY = "ready"  # usable: parsed (and, once the canon exists, passed its self-checks)
    FAILED = "failed"  # canon extraction failed


class Book(Base):
    __tablename__ = "books"
    __table_args__ = (
        # Object keys only: a host path would break the move to a bucket (§12).
        CheckConstraint("left(epub_key, 1) <> '/'", name="epub_key_is_relative"),
        CheckConstraint("word_count >= 0", name="word_count_not_negative"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)  # "bk_7f3k9q2m4x"
    title: Mapped[str] = mapped_column(Text)
    authors: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    # One canonical EPUB per book (§7), so an ISBN appears at most once. NULLs don't collide.
    isbn: Mapped[str | None] = mapped_column(Text, unique=True)
    language: Mapped[str | None] = mapped_column(Text)
    page_source: Mapped[str | None] = mapped_column(Text)  # "2023 Hardcover"; None = no pages
    word_count: Mapped[int] = mapped_column(Integer)
    status: Mapped[BookStatus] = mapped_column(
        Enum(
            BookStatus,
            name="status",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda kinds: [kind.value for kind in kinds],
        )
    )
    # SHA-256 of the original file: the same file can't be added twice.
    source_sha256: Mapped[str] = mapped_column(Text, unique=True)
    epub_key: Mapped[str] = mapped_column(Text)  # key in the private bucket
    normalization_version: Mapped[int] = mapped_column(Integer)  # pipeline.normalize rules
    parse_report: Mapped[dict[str, Any]] = mapped_column(JSONB)  # counts, labels, reasons
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Chapter(Base):
    __tablename__ = "chapters"
    __table_args__ = (
        UniqueConstraint("book_id", "order"),
        CheckConstraint('"order" >= 1', name="order_positive"),
        CheckConstraint("first_seq >= 1 AND first_seq <= last_seq", name="seq_range"),
    )

    book_id: Mapped[str] = mapped_column(
        Text, ForeignKey("books.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)  # "c12"
    order: Mapped[int] = mapped_column(Integer)
    title: Mapped[str | None] = mapped_column(Text)  # the TOC label as written
    first_seq: Mapped[int] = mapped_column(Integer)
    last_seq: Mapped[int] = mapped_column(Integer)


class Paragraph(Base):
    __tablename__ = "paragraphs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["book_id", "chapter_id"],
            ["chapters.book_id", "chapters.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("book_id", "seq"),
        CheckConstraint("seq >= 1", name="seq_positive"),
        Index("ix_paragraphs_book_id_chapter_id", "book_id", "chapter_id"),
    )

    book_id: Mapped[str] = mapped_column(Text, primary_key=True)
    id: Mapped[str] = mapped_column(Text, primary_key=True)  # "c12.p034"
    chapter_id: Mapped[str] = mapped_column(Text)
    seq: Mapped[int] = mapped_column(Integer)  # global reading order, from 1
    text: Mapped[str] = mapped_column(Text)
    norm: Mapped[str] = mapped_column(Text)  # pipeline.normalize(text)
    scene_break_before: Mapped[bool]


class PageMap(Base):
    """A print page label and the paragraph that page starts in (only when page_source is set)."""

    __tablename__ = "page_map"
    __table_args__ = (CheckConstraint("first_seq >= 1", name="first_seq_positive"),)

    book_id: Mapped[str] = mapped_column(
        Text, ForeignKey("books.id", ondelete="CASCADE"), primary_key=True
    )
    page: Mapped[str] = mapped_column(Text, primary_key=True)  # "214", or "xii"
    first_seq: Mapped[int] = mapped_column(Integer)
