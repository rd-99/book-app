"""The text window: the only book text the prompt writer sees (PRODUCT.md §8 "The text window").

Whole paragraphs of the cutoff's chapter, from its first paragraph through the cutoff paragraph,
trimmed from the front to about ``MAX_WORDS``. The cutoff paragraph is always kept, even when it
alone is longer than the cap. Nothing after the cutoff and nothing from another chapter: the
database query itself stops at the cutoff, so later text never leaves Postgres.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db import Book, Chapter, Paragraph
from pipeline.epub import ParsedBook

# Bump when the rules below change: it's part of the render key (PRODUCT.md §10).
WINDOW_VERSION = 1
MAX_WORDS = 4_000


class CutoffNotFoundError(LookupError):
    """The book has no paragraph at that position."""


@dataclass(frozen=True, slots=True)
class WindowParagraph:
    seq: int
    text: str


@dataclass(frozen=True, slots=True)
class TextWindow:
    book_title: str
    chapter_title: str | None
    paragraphs: tuple[WindowParagraph, ...]  # reading order; the last one is the cutoff

    @property
    def cutoff_seq(self) -> int:
        return self.paragraphs[-1].seq

    @property
    def word_count(self) -> int:
        return sum(count_words(paragraph.text) for paragraph in self.paragraphs)


def count_words(text: str) -> int:
    return len(text.split())


def fit(
    paragraphs: Sequence[WindowParagraph], max_words: int = MAX_WORDS
) -> tuple[WindowParagraph, ...]:
    """The longest run of whole paragraphs ending at the last one that fits in ``max_words``.

    ``paragraphs`` is the chapter from its first paragraph through the cutoff, in order.
    """
    if not paragraphs:
        msg = "a window needs at least the cutoff paragraph"
        raise ValueError(msg)
    kept: list[WindowParagraph] = []
    total = 0
    for paragraph in reversed(paragraphs):
        words = count_words(paragraph.text)
        if kept and total + words > max_words:
            break
        kept.append(paragraph)
        total += words
    return tuple(reversed(kept))


async def load_window(session: AsyncSession, book_id: str, cutoff_seq: int) -> TextWindow:
    """The window for a stored book. Raises ``CutoffNotFoundError`` for an unknown position."""
    found = (
        await session.execute(
            select(Paragraph.chapter_id, Book.title, Chapter.title)
            .join(Book, Book.id == Paragraph.book_id)
            .join(
                Chapter,
                (Chapter.book_id == Paragraph.book_id) & (Chapter.id == Paragraph.chapter_id),
            )
            .where(Paragraph.book_id == book_id, Paragraph.seq == cutoff_seq)
        )
    ).one_or_none()
    if found is None:
        msg = f"{book_id} has no paragraph {cutoff_seq}"
        raise CutoffNotFoundError(msg)
    chapter_id, book_title, chapter_title = found

    rows = await session.execute(
        select(Paragraph.seq, Paragraph.text)
        .where(
            Paragraph.book_id == book_id,
            Paragraph.chapter_id == chapter_id,
            Paragraph.seq <= cutoff_seq,  # the spoiler boundary (PRODUCT.md §8)
        )
        .order_by(Paragraph.seq)
    )
    paragraphs = [WindowParagraph(seq, text) for seq, text in rows]
    return TextWindow(book_title, chapter_title, fit(paragraphs))


def parsed_window(book: ParsedBook, cutoff_seq: int) -> TextWindow:
    """The same window, from a parsed EPUB instead of the database (for local tools and tests)."""
    cutoff = next((p for p in book.paragraphs if p.seq == cutoff_seq), None)
    if cutoff is None:
        msg = f"the book has no paragraph {cutoff_seq}"
        raise CutoffNotFoundError(msg)
    chapter = next(c for c in book.chapters if c.id == cutoff.chapter_id)
    paragraphs = [
        WindowParagraph(p.seq, p.text)
        for p in book.paragraphs
        if p.chapter_id == chapter.id and p.seq <= cutoff_seq
    ]
    return TextWindow(book.title or "", chapter.title, fit(paragraphs))
