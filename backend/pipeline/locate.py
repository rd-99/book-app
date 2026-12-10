"""Resolving "I'm here" to a position in the book (PRODUCT.md §7 "Resolving a position").

Four inputs: text read off a page photo and a typed phrase go to the matcher; a page number is
looked up in the page map; a chapter plus start, middle or end is that point. Each answer is one
to three places to confirm, labeled with the chapter and page, and the request is stored as a
``PositionRequest``.

Nothing here returns book text: a place is a position, a chapter's TOC title and a page number
(§12 licensing boundary). Locating doesn't move progress; confirming does (RUT-18).
"""

import logging
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

from sqlalchemy import CursorResult, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from db import Book, BookStatus, Chapter, PageMap, PositionInput, PositionRequest
from db.ids import new_id
from pipeline.epub.labels import parse_number
from pipeline.matcher import BookNotFoundError, Candidate, Confidence, Matcher, MatchInput
from pipeline.render import UnknownBookError

logger = logging.getLogger(__name__)

MAX_TEXT_LENGTH = 20_000  # a two-page spread is about 5,000 characters
MAX_FOOTER_LENGTH = 200


class ChapterPoint(StrEnum):
    START = "start"
    MIDDLE = "middle"
    END = "end"


class NoPageListError(LookupError):
    """The book has no page list, so page numbers mean nothing in it."""


class UnknownPageError(LookupError):
    """The book's page list has no such page."""


class UnknownChapterError(LookupError):
    """The book has no such chapter."""


@dataclass(frozen=True, slots=True)
class Where:
    """What the reader sent. ``text`` is raw: OCR with its line breaks, a phrase as typed, or a
    page number."""

    input: PositionInput
    text: str = ""
    footer_hint: str | None = None
    chapter_id: str | None = None
    point: ChapterPoint | None = None


@dataclass(frozen=True, slots=True)
class Page:
    """A print page and the paragraph it starts in."""

    label: str
    first_seq: int


@dataclass(frozen=True, slots=True)
class Place:
    """A position to confirm. No book text: a TOC title and a page number at most."""

    seq: int  # the cutoff
    label: str
    chapter_id: str
    chapter_order: int
    chapter_title: str | None
    page: str | None


@dataclass(frozen=True, slots=True)
class Located:
    request_id: str
    band: Confidence
    places: tuple[Place, ...]  # best first; empty when the band is low


def reading_order(pages: Sequence[Page]) -> list[Page]:
    """Pages as they come in the book. Two pages can start in the same long paragraph, so pages
    that tie are ordered by their number ("214" before "215", "xi" before "xii")."""
    return sorted(
        pages,
        key=lambda page: (page.first_seq, parse_number(page.label.lower()) or 0, page.label),
    )


def chapter_at(chapters: Sequence[Chapter], seq: int) -> Chapter:
    """The chapter holding ``seq``. ``chapters`` is in reading order."""
    index = bisect_right([chapter.first_seq for chapter in chapters], seq) - 1
    if index < 0 or seq > chapters[index].last_seq:
        msg = f"no chapter holds seq {seq}"
        raise LookupError(msg)
    return chapters[index]


def page_at(pages: Sequence[Page], seq: int) -> str | None:
    """The last page that has started by ``seq``, or None before the first page (or with no
    page list). ``pages`` is in reading order."""
    index = bisect_right([page.first_seq for page in pages], seq) - 1
    return pages[index].label if index >= 0 else None


def page_cutoff(pages: Sequence[Page], label: str, chapters: Sequence[Chapter]) -> tuple[str, int]:
    """A page number as typed -> (the page's label, the last paragraph that ends on it).

    A page maps to the paragraph it starts in, so it ends one paragraph before the next page's:
    a paragraph that runs over onto the next page isn't counted as read (§7: coarse input never
    rounds forward). The last page of the list ends with the chapter it starts in.
    ``pages`` is in reading order. Raises ``UnknownPageError``.
    """
    wanted = label.strip()
    index = next((i for i, page in enumerate(pages) if page.label == wanted), None)
    if index is None:  # "XII" for "xii"
        folded = wanted.casefold()
        index = next((i for i, page in enumerate(pages) if page.label.casefold() == folded), None)
    if index is None:
        raise UnknownPageError(wanted)
    page = pages[index]
    if index + 1 < len(pages):
        return page.label, max(1, pages[index + 1].first_seq - 1)
    return page.label, chapter_at(chapters, page.first_seq).last_seq


def chapter_point(chapter: Chapter, point: ChapterPoint) -> int:
    """Start is the chapter's first paragraph, middle its midpoint (rounded back), end its last."""
    if point is ChapterPoint.START:
        return chapter.first_seq
    if point is ChapterPoint.END:
        return chapter.last_seq
    return chapter.first_seq + (chapter.last_seq - chapter.first_seq) // 2


def chapter_name(chapter: Chapter) -> str:
    """The TOC title as written ("12. The Masquerade", "Epilogue"), or "Chapter 12" without one.

    The count is only a fallback: it includes prologues, so it can differ from the printed number.
    """
    title = " ".join((chapter.title or "").split())
    return title or f"Chapter {chapter.order}"


def position_label(chapter: Chapter, seq: int, page: str | None) -> str:
    """The Confirm card's line (§7): the chapter and the page, or with no page list the chapter
    and how far into it."""
    if page is not None:
        return f"{chapter_name(chapter)} · p. {page}"
    length = chapter.last_seq - chapter.first_seq + 1
    percent = round(100 * (seq - chapter.first_seq + 1) / length)
    return f"{chapter_name(chapter)} · {percent}% in"


def _place(chapters: Sequence[Chapter], seq: int, page: str | None) -> Place:
    chapter = chapter_at(chapters, seq)
    return Place(
        seq=seq,
        label=position_label(chapter, seq, page),
        chapter_id=chapter.id,
        chapter_order=chapter.order,
        chapter_title=chapter.title,
        page=page,
    )


def _matched_place(
    chapters: Sequence[Chapter], pages: Sequence[Page], candidate: Candidate
) -> Place:
    # The cutoff is the last matched paragraph, which often runs over onto the next page. The
    # page to show is the one the reader photographed: where the paragraph before it sits.
    shown = max(candidate.first_seq, candidate.last_seq - 1)
    return _place(chapters, candidate.last_seq, page_at(pages, shown))


def _stored(seq: int, candidate: Candidate | None = None) -> dict[str, Any]:
    return {
        "seq": seq,
        "first_seq": candidate.first_seq if candidate else seq,
        "confidence": round(candidate.confidence, 4) if candidate else None,
        "matched_words": candidate.matched_words if candidate else None,
    }


async def locate(session: AsyncSession, matcher: Matcher, book_id: str, where: Where) -> Located:
    """Where the reader is, as places to confirm. Stores the request and commits.

    Raises ``UnknownBookError``, ``NoPageListError``, ``UnknownPageError`` or
    ``UnknownChapterError``; nothing is stored then.
    """
    book = await session.get(Book, book_id)
    if book is None or book.status is not BookStatus.READY:
        raise UnknownBookError(book_id)
    chapters = list(
        await session.scalars(
            select(Chapter).where(Chapter.book_id == book_id).order_by(Chapter.first_seq)
        )
    )
    pages: list[Page] = []
    if book.page_source is not None:
        rows = await session.execute(
            select(PageMap.page, PageMap.first_seq).where(PageMap.book_id == book_id)
        )
        pages = reading_order([Page(label, first_seq) for label, first_seq in rows])

    raw_text: str | None = where.text
    confidence: float | None = None
    if where.input is PositionInput.PAGE:
        if book.page_source is None:
            raise NoPageListError(book_id)
        page, seq = page_cutoff(pages, where.text, chapters)
        band, places, stored = Confidence.HIGH, (_place(chapters, seq, page),), [_stored(seq)]
    elif where.input is PositionInput.CHAPTER:
        chapter = next((c for c in chapters if c.id == where.chapter_id), None)
        if chapter is None or where.point is None:
            raise UnknownChapterError(where.chapter_id)
        seq = chapter_point(chapter, where.point)
        # Coarse, so it's always confirmed (§7): medium, never high.
        band = Confidence.MEDIUM
        places, stored = (_place(chapters, seq, page_at(pages, seq)),), [_stored(seq)]
        raw_text = f"{chapter.id} {where.point}"
    else:
        try:
            result = await matcher.match(
                session,
                book_id,
                where.text,
                where.footer_hint,
                kind=MatchInput(where.input.value),
            )
        except BookNotFoundError:
            raise UnknownBookError(book_id) from None
        band = result.band
        places = tuple(_matched_place(chapters, pages, c) for c in result.candidates)
        stored = [_stored(c.last_seq, c) for c in result.candidates]
        confidence = result.candidates[0].confidence if result.candidates else None

    request_id = new_id("pr")
    session.add(
        PositionRequest(
            id=request_id,
            book_id=book_id,
            input=where.input,
            raw_text=raw_text,
            footer_hint=where.footer_hint,
            candidates=stored,
            band=band.value,
            confidence=confidence,
        )
    )
    await session.commit()
    # Counts only: never the text.
    logger.info("located %s in %s: %s, %d candidates", where.input, book_id, band, len(places))
    return Located(request_id=request_id, band=band, places=places)


async def purge_position_text(session: AsyncSession, older_than_days: int) -> int:
    """Delete what readers' devices sent (``raw_text``, ``footer_hint``) from requests older than
    ``older_than_days`` (§12 "Retention"). The rows stay. Commits; returns how many were cleared."""
    before = datetime.now(UTC) - timedelta(days=older_than_days)
    result = await session.execute(
        update(PositionRequest)
        .where(
            PositionRequest.created_at < before,
            or_(PositionRequest.raw_text.is_not(None), PositionRequest.footer_hint.is_not(None)),
        )
        .values(raw_text=None, footer_hint=None)
    )
    await session.commit()
    return result.rowcount if isinstance(result, CursorResult) else 0
