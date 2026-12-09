"""The matcher against Postgres: ingestion stores the shingle index, the matcher loads it once
(PRODUCT.md §7 "Resolving a position", §12 "Data stores")."""

import logging
from pathlib import Path

import pytest
from sqlalchemy import delete, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.storage import Bucket, LocalStorage
from db import Paragraph, ShingleIndex
from pipeline.ingest import ingest_epub
from pipeline.matcher import (
    BookNotFoundError,
    Confidence,
    Matcher,
    MatchInput,
    MatchThresholds,
    load_index,
)
from pipeline.normalize import NORMALIZATION_VERSION
from pipeline.shingles import SHINGLE_SIZE, ShingleTable, book_words, build_shingles
from tests.epub_builder import words
from tests.test_ingest import book_epub

pytestmark = pytest.mark.anyio

WORDS_PER_BOOK = 3 * 10 * 40  # book_epub: 3 chapters of 10 paragraphs of 40 words


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path, Bucket.PRIVATE)


async def add_book(session: AsyncSession, storage: LocalStorage, tag: str = "a") -> str:
    return (await ingest_epub(book_epub(tag), session=session, storage=storage)).book_id


def page(tag: str, chapter: int, first: int, last: int) -> str:
    """Paragraphs ``first..last`` (0-based) of a chapter of ``book_epub(tag)``."""
    return "\n".join(words(f"{tag}{chapter}p{i}") for i in range(first, last + 1))


async def test_ingestion_stores_the_index_of_the_books_words(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id = await add_book(db_session, storage)
    stored = await db_session.get_one(ShingleIndex, book_id)
    assert stored.shingle_size == SHINGLE_SIZE
    assert stored.normalization_version == NORMALIZATION_VERSION

    norms = await db_session.scalars(
        select(Paragraph.norm).where(Paragraph.book_id == book_id).order_by(Paragraph.seq)
    )
    book, _ = book_words(norms)
    assert len(book) == WORDS_PER_BOOK
    table = ShingleTable.unpack(stored.hashes, stored.positions)
    assert len(table) == WORDS_PER_BOOK - SHINGLE_SIZE + 1
    assert table == build_shingles(book)


async def test_the_index_goes_when_the_book_does(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id = await add_book(db_session, storage)
    await db_session.execute(delete(ShingleIndex).where(ShingleIndex.book_id == book_id))
    db_session.add(
        ShingleIndex(
            book_id=book_id,
            shingle_size=SHINGLE_SIZE,
            normalization_version=NORMALIZATION_VERSION,
            hashes=b"\0" * 8,
            positions=b"\0" * 8,  # not one 4-byte position per 8-byte hash
        )
    )
    with pytest.raises(IntegrityError, match="hashes_match_positions"):
        await db_session.flush()


async def test_a_page_resolves_through_the_stored_index(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id = await add_book(db_session, storage)
    matcher = Matcher()
    # Chapter 2, paragraphs 3-5: seq 14..16.
    result = await matcher.match(db_session, book_id, page("a", 2, 3, 5))
    assert result.band is Confidence.HIGH
    (found,) = result.candidates
    assert (found.first_seq, found.last_seq) == (14, 16)

    typed = " ".join(words("a3p9").split()[30:36]).replace("w3", "w8", 1)
    phrase = await matcher.match(db_session, book_id, typed, kind=MatchInput.PHRASE)
    assert phrase.band is Confidence.HIGH
    assert phrase.candidates[0].last_seq == 30


async def test_a_book_is_loaded_once_and_then_matched_from_memory(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id = await add_book(db_session, storage)
    matcher = Matcher()
    statements: list[str] = []
    connection = (await db_session.connection()).sync_connection
    assert connection is not None
    event.listen(connection, "before_cursor_execute", lambda *args: statements.append(args[2]))

    first = await matcher.index(db_session, book_id)
    loads = len(statements)
    assert loads > 0
    assert await matcher.index(db_session, book_id) is first
    await matcher.match(db_session, book_id, page("a", 1, 0, 2))
    assert len(statements) == loads
    assert matcher.loaded == (book_id,)


async def test_the_matcher_keeps_the_most_recently_used_books(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    a, b, c = [await add_book(db_session, storage, tag) for tag in "abc"]
    matcher = Matcher(max_books=2)
    await matcher.index(db_session, a)
    await matcher.index(db_session, b)
    await matcher.index(db_session, a)  # a is now the most recently used
    await matcher.index(db_session, c)
    assert matcher.loaded == (a, c)
    # Each book matches only its own pages.
    assert (await matcher.match(db_session, c, page("c", 1, 0, 2))).band is Confidence.HIGH
    assert (await matcher.match(db_session, c, page("a", 1, 0, 2))).band is Confidence.LOW
    with pytest.raises(ValueError, match="at least one book"):
        Matcher(max_books=0)


async def test_the_matcher_uses_its_thresholds(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id = await add_book(db_session, storage)
    strict = Matcher(MatchThresholds(min_words_photo=10_000))
    assert (await strict.match(db_session, book_id, page("a", 1, 0, 2))).band is Confidence.LOW


@pytest.mark.parametrize("stale", ["missing", "old rules", "wrong size"])
async def test_a_book_without_a_current_index_is_indexed_in_memory(
    db_session: AsyncSession, storage: LocalStorage, caplog: pytest.LogCaptureFixture, stale: str
) -> None:
    book_id = await add_book(db_session, storage)
    stored = await db_session.get_one(ShingleIndex, book_id)
    if stale == "missing":  # a book added before the index existed
        await db_session.delete(stored)
    elif stale == "old rules":
        stored.normalization_version = NORMALIZATION_VERSION - 1
    else:  # an index that doesn't fit the book's words
        stored.hashes, stored.positions = stored.hashes[:80], stored.positions[:40]
    await db_session.flush()

    with caplog.at_level(logging.WARNING, logger="pipeline.matcher"):
        index = await load_index(db_session, book_id)
    assert len(index.shingles) == WORDS_PER_BOOK - SHINGLE_SIZE + 1
    assert (stale == "wrong size") or "no current shingle index" in caplog.text
    result = await Matcher().match(db_session, book_id, page("a", 3, 7, 9))
    assert result.candidates[0].last_seq == 30


async def test_an_unknown_book_is_an_error(db_session: AsyncSession) -> None:
    with pytest.raises(BookNotFoundError, match="bk_nope isn't in the catalog"):
        await Matcher().index(db_session, "bk_nope")
