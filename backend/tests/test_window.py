"""The text window (PRODUCT.md §8 "The text window" and "Tests")."""

from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.storage import Bucket, LocalStorage
from db import Paragraph
from pipeline.ingest import ingest_epub
from pipeline.window import (
    MAX_WORDS,
    CutoffNotFoundError,
    WindowParagraph,
    fit,
    load_window,
)
from tests.epub_builder import Doc, build_epub, chapter

pytestmark = pytest.mark.anyio


def para(seq: int, words: int = 40) -> WindowParagraph:
    return WindowParagraph(seq, " ".join(f"s{seq}w{i}" for i in range(words)))


def seqs(paragraphs: tuple[WindowParagraph, ...]) -> list[int]:
    return [paragraph.seq for paragraph in paragraphs]


def test_a_short_chapter_fits_whole() -> None:
    chapter_so_far = [para(seq) for seq in range(1, 11)]
    assert fit(chapter_so_far) == tuple(chapter_so_far)


def test_the_cap_drops_whole_paragraphs_from_the_front() -> None:
    chapter_so_far = [para(seq) for seq in range(1, 11)]  # 40 words each
    assert seqs(fit(chapter_so_far, max_words=100)) == [9, 10]
    assert seqs(fit(chapter_so_far, max_words=120)) == [8, 9, 10]  # exactly at the cap fits


def test_a_cutoff_paragraph_longer_than_the_cap_is_kept_whole() -> None:
    window = fit([para(1), para(2, words=500)], max_words=100)
    assert window == (para(2, words=500),)


def test_the_default_cap_is_about_4000_words() -> None:
    window = fit([para(seq) for seq in range(1, 151)])  # 6,000 words
    words = sum(len(paragraph.text.split()) for paragraph in window)
    assert MAX_WORDS - 40 < words <= MAX_WORDS
    assert window[-1].seq == 150


def test_a_window_needs_the_cutoff_paragraph() -> None:
    with pytest.raises(ValueError, match="cutoff"):
        fit([])


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path, Bucket.PRIVATE)


async def stored_book(
    session: AsyncSession, storage: LocalStorage, *, sizes: tuple[int, ...] = (10, 10, 10)
) -> tuple[str, list[Paragraph]]:
    """A synthetic book with ``sizes[i]`` paragraphs of 40 made-up words in chapter i + 1."""
    docs = [
        Doc(f"ch{i}.xhtml", chapter(f"s{i}", f"Chapter {i}", f"t{i}", count=count))
        for i, count in enumerate(sizes, 1)
    ]
    toc = [(f"Chapter {i}", f"ch{i}.xhtml#s{i}") for i in range(1, len(sizes) + 1)]
    result = await ingest_epub(build_epub(docs, toc), session=session, storage=storage)
    rows = await session.scalars(
        select(Paragraph).where(Paragraph.book_id == result.book_id).order_by(Paragraph.seq)
    )
    return result.book_id, list(rows)


async def test_a_cutoff_at_a_chapters_first_paragraph_is_just_that_paragraph(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id, rows = await stored_book(db_session, storage)
    second_chapter = [row for row in rows if row.chapter_id == rows[-1].chapter_id]
    first = second_chapter[0]
    window = await load_window(db_session, book_id, first.seq)
    assert seqs(window.paragraphs) == [first.seq]
    assert window.book_title == "A Test Book"
    assert window.chapter_title == "Chapter 3"


async def test_every_window_runs_from_the_chapter_start_to_the_cutoff_and_no_further(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id, rows = await stored_book(db_session, storage)
    for cutoff in rows:
        window = await load_window(db_session, book_id, cutoff.seq)
        chapter_so_far = [
            row.seq for row in rows if row.chapter_id == cutoff.chapter_id and row.seq <= cutoff.seq
        ]
        assert seqs(window.paragraphs) == chapter_so_far  # never the previous chapter


async def test_a_long_chapter_is_capped_and_still_ends_at_the_cutoff(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id, rows = await stored_book(db_session, storage, sizes=(5, 120))  # 4,800-word chapter
    window = await load_window(db_session, book_id, rows[-1].seq)
    assert window.cutoff_seq == rows[-1].seq
    assert window.word_count <= MAX_WORDS
    assert len(window.paragraphs) == MAX_WORDS // 40


@pytest.mark.parametrize("position", [0, -1, 10_000])
async def test_an_unknown_position_is_refused(
    db_session: AsyncSession, storage: LocalStorage, position: int
) -> None:
    book_id, _ = await stored_book(db_session, storage)
    with pytest.raises(CutoffNotFoundError):
        await load_window(db_session, book_id, position)


async def test_an_unknown_book_is_refused(db_session: AsyncSession) -> None:
    with pytest.raises(CutoffNotFoundError):
        await load_window(db_session, "bk_missing", 1)
