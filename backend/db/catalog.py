"""The catalog: books and their parsed text (PRODUCT.md §7 "Data model").

Chapter, paragraph and page IDs come from the parser (``c12``, ``c12.p034``) and are unique
within a book, so every child table is keyed by ``(book_id, id)``. Text stays in Postgres: no
API returns it (§12, licensing boundary).

A book is public (on the shelf, for every reader) or private (imported by one reader, who alone
can see it): §7 "Where books come from". ``pipeline.books`` decides who sees what.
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
    text,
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


class Ownership(StrEnum):
    PUBLIC = "public"  # on the shelf: added by us from a public source, seen by every reader
    PRIVATE = "private"  # imported by one reader (``owner_id``), who alone can see it


_PUBLIC = text("ownership = 'public'")
_PRIVATE = text("ownership = 'private'")


class Book(Base):
    __tablename__ = "books"
    __table_args__ = (
        # Object keys only: a host path would break the move to a bucket (§12).
        CheckConstraint("left(epub_key, 1) <> '/'", name="epub_key_is_relative"),
        CheckConstraint("word_count >= 0", name="word_count_not_negative"),
        CheckConstraint(
            "(ownership = 'private') = (owner_id IS NOT NULL)", name="private_has_owner"
        ),
        # Where a public book was downloaded from. A reader's own file has no such source.
        CheckConstraint(
            "ownership = 'public' OR (source_site IS NULL AND source_url IS NULL)",
            name="source_is_public_only",
        ),
        # The shelf has one canonical EPUB per book (§7): a file, and an ISBN, at most once.
        Index(
            "uq_books_public_source_sha256", "source_sha256", unique=True, postgresql_where=_PUBLIC
        ),
        Index("uq_books_public_isbn", "isbn", unique=True, postgresql_where=_PUBLIC),
        # A reader has one copy of a file. Two readers can each import the same one.
        Index(
            "uq_books_owner_source_sha256",
            "owner_id",
            "source_sha256",
            unique=True,
            postgresql_where=_PRIVATE,
        ),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)  # "bk_7f3k9q2m4x"
    title: Mapped[str] = mapped_column(Text)
    authors: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    ownership: Mapped[Ownership] = mapped_column(
        Enum(
            Ownership,
            name="ownership",
            native_enum=False,
            create_constraint=True,
            length=16,
            values_callable=lambda kinds: [kind.value for kind in kinds],
        )
    )
    # RESTRICT: deleting a reader must go through ``pipeline.imports.delete_import`` for each of
    # their books, or the files would be left behind.
    owner_id: Mapped[str | None] = mapped_column(
        Text, ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    source_site: Mapped[str | None] = mapped_column(Text)  # "Project Gutenberg"
    source_url: Mapped[str | None] = mapped_column(Text)  # the exact file that was downloaded
    isbn: Mapped[str | None] = mapped_column(Text)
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
    source_sha256: Mapped[str] = mapped_column(Text)  # of the original file
    # Named by that hash, so two readers who import the same file share one stored object.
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
