"""The catalog and a reader's library (PRODUCT.md §7 "Progress", "Editions"; §12 "API surface").

Search finds ready books by title or author: the public shelf and the reader's own imports
(``pipeline.books``). A book's details are its title, authors, word
count, which print edition its pages match and its chapter list. A library entry is a book and
how far the reader has got, with a label like the Confirm card's. None of it is book text
(§12 licensing boundary): chapter titles come from the TOC.

Progress moves two ways: ``advance_progress`` only ever moves it forward, for confirmed
requests (§7: "moves forward automatically"); ``set_progress`` sets it to anything, including
back, for the reader's own edits (§7: "The user can edit it, including moving it back").
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db import Book, Chapter, PageMap, UserBook
from pipeline.books import visible_book, visible_to
from pipeline.epub.parser import PRINT_EDITION
from pipeline.locate import (
    Page,
    Place,
    chapter_at,
    page_at,
    place_at,
    position_label,
    reading_order,
)
from pipeline.styles import visible_style

SEARCH_LIMIT = 20
NOT_STARTED = "Not started"


class NotInLibraryError(LookupError):
    """The book isn't in the reader's library."""


class SeqOutOfRangeError(ValueError):
    """Not a position in the book: 0 (not started) up to its last paragraph."""


@dataclass(frozen=True, slots=True)
class BookDetails:
    book: Book
    chapters: tuple[Chapter, ...]  # reading order


@dataclass(frozen=True, slots=True)
class Entry:
    """A book in a library, with the reader's progress."""

    book: Book
    furthest_seq: int
    progress_label: str
    style_id: str | None  # the style set for this book; none for the reader's default
    added_at: datetime
    updated_at: datetime


def page_source_label(page_source: str | None) -> str | None:
    """Which print edition page numbers match (§7 "Editions"): "Pages match the 2023
    Hardcover", or None with no page list. The parser's own fallback reads mid-sentence."""
    if not page_source:
        return None
    return f"Pages match the {page_source.lower() if page_source == PRINT_EDITION else page_source}"


def _like(text: str) -> str:
    """A LIKE pattern for ``text`` anywhere, with its own % and _ taken literally."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


async def search_catalog(session: AsyncSession, reader: str, query: str) -> list[Book]:
    """The books ``reader`` can see whose title or an author contains ``query``, ignoring case.
    Books still processing (or failed), and other readers' imports, never show up."""
    pattern = _like(" ".join(query.split()))
    rows = await session.scalars(
        select(Book)
        .where(
            visible_to(reader),
            or_(
                Book.title.ilike(pattern, escape="\\"),
                func.array_to_string(Book.authors, " ").ilike(pattern, escape="\\"),
            ),
        )
        .order_by(func.lower(Book.title), Book.id)
        .limit(SEARCH_LIMIT)
    )
    return list(rows)


async def _chapters(session: AsyncSession, book_id: str) -> list[Chapter]:
    rows = await session.scalars(
        select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.first_seq)
    )
    return list(rows)


async def _pages(session: AsyncSession, book: Book) -> list[Page]:
    if book.page_source is None:
        return []
    rows = await session.execute(
        select(PageMap.page, PageMap.first_seq).where(PageMap.book_id == book.id)
    )
    return reading_order([Page(label, first_seq) for label, first_seq in rows])


async def book_details(session: AsyncSession, reader: str, book_id: str) -> BookDetails:
    """A book ``reader`` can see and its chapters. Raises ``UnknownBookError``."""
    book = await visible_book(session, reader, book_id)
    return BookDetails(book, tuple(await _chapters(session, book_id)))


def progress_label(chapters: Sequence[Chapter], pages: Sequence[Page], seq: int) -> str:
    """Where ``seq`` is, as the Confirm card says it (§7): "Ch 12 · p. 214", or with no page
    list the chapter and how far into it. ``seq`` 0 is "Not started"."""
    if seq < 1:
        return NOT_STARTED
    return position_label(chapter_at(chapters, seq), seq, page_at(pages, seq))


async def place_label(session: AsyncSession, book: Book, seq: int) -> str:
    """Where ``seq`` is, as on the Confirm card."""
    return progress_label(await _chapters(session, book.id), await _pages(session, book), seq)


async def places(session: AsyncSession, book: Book, seqs: Sequence[int]) -> list[Place]:
    """Where each of ``seqs`` is, in the order given."""
    if not seqs:
        return []
    chapters, pages = await _chapters(session, book.id), await _pages(session, book)
    return [place_at(chapters, seq, page_at(pages, seq)) for seq in seqs]


async def _entry(session: AsyncSession, book: Book, row: UserBook) -> Entry:
    chapters = await _chapters(session, book.id)
    label = progress_label(chapters, await _pages(session, book), row.furthest_seq)
    return Entry(book, row.furthest_seq, label, row.style_id, row.added_at, row.updated_at)


async def _row(session: AsyncSession, user_id: str, book_id: str) -> UserBook | None:
    return await session.get(UserBook, (user_id, book_id), populate_existing=True)


async def library(session: AsyncSession, user_id: str) -> list[Entry]:
    """The reader's books, most recently changed first."""
    rows = await session.execute(
        select(UserBook, Book)
        .join(Book, Book.id == UserBook.book_id)
        .where(UserBook.user_id == user_id)
        .order_by(UserBook.updated_at.desc(), UserBook.book_id)
    )
    return [await _entry(session, book, row) for row, book in rows]


async def library_entry(session: AsyncSession, user_id: str, book_id: str) -> Entry:
    """One book of the reader's library. Raises ``NotInLibraryError``."""
    row = await _row(session, user_id, book_id)
    if row is None:
        raise NotInLibraryError(book_id)
    return await _entry(session, await session.get_one(Book, book_id), row)


async def add_to_library(session: AsyncSession, user_id: str, book_id: str) -> tuple[Entry, bool]:
    """Add a book the reader can see, not started. Adding it again changes nothing. Returns the
    entry and whether it's new. Raises ``UnknownBookError``. Doesn't commit."""
    book = await visible_book(session, user_id, book_id)
    added = await session.scalar(
        insert(UserBook)
        .values(user_id=user_id, book_id=book_id)
        .on_conflict_do_nothing()
        .returning(UserBook.book_id)
    )
    row = await session.get_one(UserBook, (user_id, book_id), populate_existing=True)
    return await _entry(session, book, row), added is not None


async def _last_seq(session: AsyncSession, book_id: str) -> int:
    return (
        await session.scalar(
            select(func.coalesce(func.max(Chapter.last_seq), 0)).where(Chapter.book_id == book_id)
        )
        or 0
    )


async def _check_seq(session: AsyncSession, book_id: str, seq: int, *, lowest: int) -> None:
    if not lowest <= seq <= await _last_seq(session, book_id):
        raise SeqOutOfRangeError(seq)


async def set_progress(session: AsyncSession, user_id: str, book_id: str, seq: int) -> Entry:
    """The reader's own edit: any position from 0 (not started) to the last paragraph, so it
    can move back. Raises ``NotInLibraryError`` or ``SeqOutOfRangeError``. Doesn't commit."""
    row = await _row(session, user_id, book_id)
    if row is None:
        raise NotInLibraryError(book_id)
    await _check_seq(session, book_id, seq, lowest=0)
    row.furthest_seq = seq
    await session.flush()
    return await library_entry(session, user_id, book_id)


async def set_style(
    session: AsyncSession, user_id: str, book_id: str, style_id: str | None
) -> Entry:
    """Set the style for the book's new images, or with None go back to the reader's default.
    Raises ``NotInLibraryError`` or ``UnknownStyleError``. Doesn't commit."""
    row = await _row(session, user_id, book_id)
    if row is None:
        raise NotInLibraryError(book_id)
    if style_id is not None:
        await visible_style(session, user_id, style_id)
    row.style_id = style_id
    await session.flush()
    return await library_entry(session, user_id, book_id)


async def advance_progress(session: AsyncSession, user_id: str, book_id: str, seq: int) -> int:
    """A confirmed request at ``seq``: progress moves forward to it, never back. Adds the book
    to the library if it isn't there. Returns the furthest seq now. Raises
    ``UnknownBookError`` or ``SeqOutOfRangeError``. Doesn't commit."""
    await visible_book(session, user_id, book_id)
    await _check_seq(session, book_id, seq, lowest=1)
    statement = insert(UserBook).values(user_id=user_id, book_id=book_id, furthest_seq=seq)
    furthest = func.greatest(UserBook.furthest_seq, statement.excluded.furthest_seq)
    result = await session.execute(
        statement.on_conflict_do_update(
            index_elements=[UserBook.user_id, UserBook.book_id],
            set_={
                "furthest_seq": furthest,
                "updated_at": func.now(),
            },
        ).returning(UserBook.furthest_seq)
    )
    return result.scalar_one()
