"""The catalog and library service (PRODUCT.md §7 "Progress", "Editions"; §12 "API surface").

Each test works in a rolled-back session, as the built-in reader or a reader of its own.
"""

from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.storage import Bucket, LocalStorage
from db import LOCAL_READER_ID, Book, BookStatus, User, UserBook
from pipeline import library as lib
from pipeline.ingest import ingest_epub
from pipeline.render import UnknownBookError
from tests.test_ingest import book_epub

pytestmark = pytest.mark.anyio


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path, Bucket.PRIVATE)


async def add(
    session: AsyncSession, storage: LocalStorage, tag: str, *, title: str, pages: bool = False
) -> str:
    """Three chapters of ten paragraphs (seq 1..30); with pages, "1", "2", "3" start each."""
    data = book_epub(tag, title=title, pages=pages)
    return (await ingest_epub(data, session=session, storage=storage)).book_id


@pytest.fixture
async def book_id(db_session: AsyncSession, storage: LocalStorage) -> str:
    return await add(db_session, storage, "libplain", title="Plain Tale of Libraries")


@pytest.fixture
async def reader(db_session: AsyncSession) -> str:
    """A reader of the test's own, so the built-in reader's real library doesn't matter."""
    db_session.add(User(id="us_testreader"))
    await db_session.flush()
    return "us_testreader"


async def furthest(session: AsyncSession, reader: str, book_id: str) -> int | None:
    return await session.scalar(
        select(UserBook.furthest_seq).where(UserBook.user_id == reader, UserBook.book_id == book_id)
    )


# Catalog


async def test_search_finds_ready_books_by_title_or_author_ignoring_case(
    db_session: AsyncSession, storage: LocalStorage, book_id: str
) -> None:
    await db_session.execute(
        update(Book).where(Book.id == book_id).values(authors=["Quillon Marsh"])
    )
    by_title = await lib.search_catalog(db_session, LOCAL_READER_ID, "tale of LIB")
    by_author = await lib.search_catalog(db_session, LOCAL_READER_ID, "quillon")
    assert [book.id for book in by_title] == [book_id]
    assert [book.id for book in by_author] == [book_id]
    assert (
        await lib.search_catalog(db_session, LOCAL_READER_ID, "Plain   Tale") == by_title
    )  # spaces collapsed


async def test_a_book_still_processing_never_shows_up_in_search(
    db_session: AsyncSession, book_id: str
) -> None:
    for status in (BookStatus.PROCESSING, BookStatus.FAILED):
        await db_session.execute(update(Book).where(Book.id == book_id).values(status=status))
        assert await lib.search_catalog(db_session, LOCAL_READER_ID, "Plain Tale") == []
        with pytest.raises(UnknownBookError):
            await lib.book_details(db_session, LOCAL_READER_ID, book_id)


async def test_search_takes_percent_and_underscore_literally(
    db_session: AsyncSession, book_id: str
) -> None:
    assert await lib.search_catalog(db_session, LOCAL_READER_ID, "%") == []
    assert await lib.search_catalog(db_session, LOCAL_READER_ID, "Plain_Tale") == []


async def test_details_list_the_chapters_in_reading_order(
    db_session: AsyncSession, book_id: str
) -> None:
    details = await lib.book_details(db_session, LOCAL_READER_ID, book_id)
    assert details.book.title == "Plain Tale of Libraries"
    assert [(c.id, c.order, c.title) for c in details.chapters] == [
        ("c1", 1, "Chapter 1"),
        ("c2", 2, "Chapter 2"),
        ("c3", 3, "Chapter 3"),
    ]


@pytest.mark.parametrize(
    ("page_source", "label"),
    [
        (None, None),
        ("2023 Hardcover", "Pages match the 2023 Hardcover"),
        ("Print edition", "Pages match the print edition"),  # the parser's fallback
    ],
)
def test_the_page_source_label_says_which_edition_pages_match(
    page_source: str | None, label: str | None
) -> None:
    assert lib.page_source_label(page_source) == label


# Library and progress


async def test_adding_a_book_twice_keeps_one_entry_not_started(
    db_session: AsyncSession, reader: str, book_id: str
) -> None:
    entry, added = await lib.add_to_library(db_session, reader, book_id)
    assert added
    assert (entry.furthest_seq, entry.progress_label) == (0, "Not started")
    await lib.set_progress(db_session, reader, book_id, 7)

    again, added_again = await lib.add_to_library(db_session, reader, book_id)
    assert not added_again
    assert again.furthest_seq == 7  # unchanged
    assert [e.book.id for e in await lib.library(db_session, reader)] == [book_id]


async def test_only_ready_books_can_be_added(
    db_session: AsyncSession, reader: str, book_id: str
) -> None:
    await db_session.execute(
        update(Book).where(Book.id == book_id).values(status=BookStatus.PROCESSING)
    )
    with pytest.raises(UnknownBookError):
        await lib.add_to_library(db_session, reader, book_id)
    with pytest.raises(UnknownBookError):
        await lib.add_to_library(db_session, reader, "bk_nosuchbook")


async def test_set_progress_moves_back_and_forward_within_the_book(
    db_session: AsyncSession, reader: str, book_id: str
) -> None:
    await lib.add_to_library(db_session, reader, book_id)
    assert (await lib.set_progress(db_session, reader, book_id, 25)).furthest_seq == 25
    back = await lib.set_progress(db_session, reader, book_id, 4)
    assert (back.furthest_seq, back.progress_label) == (4, "Chapter 1 · 40% in")
    assert (await lib.set_progress(db_session, reader, book_id, 0)).progress_label == "Not started"
    for outside in (31, -1):
        with pytest.raises(lib.SeqOutOfRangeError):
            await lib.set_progress(db_session, reader, book_id, outside)
    assert await furthest(db_session, reader, book_id) == 0


async def test_set_progress_needs_the_book_in_the_library(
    db_session: AsyncSession, reader: str, book_id: str
) -> None:
    with pytest.raises(lib.NotInLibraryError):
        await lib.set_progress(db_session, reader, book_id, 3)


async def test_advance_progress_never_moves_back(
    db_session: AsyncSession, reader: str, book_id: str
) -> None:
    assert await lib.advance_progress(db_session, reader, book_id, 18) == 18  # adds the book
    assert await lib.advance_progress(db_session, reader, book_id, 9) == 18
    assert await lib.advance_progress(db_session, reader, book_id, 18) == 18
    assert await lib.advance_progress(db_session, reader, book_id, 22) == 22
    assert await furthest(db_session, reader, book_id) == 22
    for outside in (0, 31):
        with pytest.raises(lib.SeqOutOfRangeError):
            await lib.advance_progress(db_session, reader, book_id, outside)
    assert await furthest(db_session, reader, book_id) == 22


async def test_progress_labels_use_pages_when_the_book_has_them(
    db_session: AsyncSession, storage: LocalStorage, reader: str
) -> None:
    paged = await add(db_session, storage, "libpaged", title="Paged Tale", pages=True)
    await lib.add_to_library(db_session, reader, paged)
    entry = await lib.set_progress(db_session, reader, paged, 15)
    assert entry.progress_label == "Chapter 2 · p. 2"
    assert entry.book.page_source == "Print edition"


async def test_each_reader_has_a_library_of_their_own(
    db_session: AsyncSession, reader: str, book_id: str
) -> None:
    await lib.advance_progress(db_session, reader, book_id, 12)
    assert book_id not in {e.book.id for e in await lib.library(db_session, LOCAL_READER_ID)}
    (entry,) = await lib.library(db_session, reader)
    assert (entry.book.id, entry.furthest_seq) == (book_id, 12)
    assert entry.progress_label == "Chapter 2 · 20% in"


async def test_the_library_lists_the_most_recently_changed_book_first(
    db_session: AsyncSession, storage: LocalStorage, reader: str, book_id: str
) -> None:
    other = await add(db_session, storage, "libother", title="Other Tale")
    await lib.add_to_library(db_session, reader, book_id)
    await lib.add_to_library(db_session, reader, other)
    # One transaction means one now(): move the first book's change later by hand.
    await db_session.execute(
        update(UserBook)
        .where(UserBook.book_id == book_id)
        .values(updated_at=UserBook.updated_at + timedelta(seconds=1))
    )
    assert [e.book.id for e in await lib.library(db_session, reader)] == [book_id, other]
