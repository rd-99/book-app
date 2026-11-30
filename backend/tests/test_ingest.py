"""`ingest_epub`: store, parse and write a book in one transaction (PRODUCT.md §7, §12)."""

import hashlib
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

import pipeline.ingest
from adapters.storage import Bucket, LocalStorage
from app.settings import Environment
from db import Book, BookStatus, Chapter, PageMap, Paragraph
from pipeline.epub import parse_epub
from pipeline.ingest import IngestRefusedError, epub_key, ingest_epub
from pipeline.normalize import NORMALIZATION_VERSION
from tests.epub_builder import Doc, build_epub, paragraphs
from tests.helpers import stored_files

pytestmark = pytest.mark.anyio

REPO_ROOT = Path(__file__).resolve().parents[2]


def book_epub(
    tag: str = "a",
    *,
    chapters: int = 3,
    title: str | None = "A Test Book",
    isbn: str | None = None,
    pages: bool = False,
) -> bytes:
    """A small valid book: 10 paragraphs of 40 words per chapter. ``tag`` makes the file unique."""
    docs = []
    for i in range(1, chapters + 1):
        page = f'<span epub:type="pagebreak" id="pg{i}"/>' if pages else ""
        body = f'<section id="s{i}"><h1>Chapter {i}</h1>{page}{paragraphs(f"{tag}{i}")}</section>'
        docs.append(Doc(f"ch{i}.xhtml", body))
    return build_epub(
        docs,
        [(f"Chapter {i}", f"ch{i}.xhtml#s{i}") for i in range(1, chapters + 1)],
        title=title,
        identifiers=[("ISBN", isbn)] if isbn else [],
        page_list=[(str(i), f"ch{i}.xhtml#pg{i}") for i in range(1, chapters + 1)] if pages else (),
    )


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path, Bucket.PRIVATE)


async def ingest(
    data: bytes,
    session: AsyncSession,
    storage: LocalStorage,
    *,
    env: Environment = Environment.TEST,
    skip_canon: bool = False,
) -> pipeline.ingest.IngestResult:
    return await ingest_epub(data, session=session, storage=storage, env=env, skip_canon=skip_canon)


async def count(session: AsyncSession, model: type, book_id: str | None = None) -> int:
    query = select(func.count()).select_from(model)
    if book_id is not None:
        query = query.where(model.book_id == book_id)  # type: ignore[attr-defined]
    return (await session.execute(query)).scalar_one()


async def test_rows_match_the_parser_report(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    data = book_epub(pages=True, isbn="978-0-306-40615-7")
    result = await ingest(data, db_session, storage)
    report = result.report

    assert result.book_id.startswith("bk_")
    assert len(result.book_id) == len("bk_") + 10
    assert await count(db_session, Chapter, result.book_id) == report.chapter_count == 3
    assert await count(db_session, Paragraph, result.book_id) == report.paragraph_count == 30
    assert await count(db_session, PageMap, result.book_id) == report.page_count == 3

    book = await db_session.get_one(Book, result.book_id)
    assert book.title == "A Test Book"
    assert book.authors == ["Test Author"]
    assert book.isbn == "9780306406157"
    assert book.page_source == "Print edition"
    assert book.word_count == report.word_count == 1200
    assert book.status is BookStatus.PROCESSING  # canon isn't ready
    assert book.normalization_version == NORMALIZATION_VERSION
    assert book.parse_report["paragraph_count"] == 30

    # The rows are the parser's output, unchanged.
    parsed = parse_epub(data)
    rows = (
        await db_session.execute(
            select(Paragraph).where(Paragraph.book_id == book.id).order_by(Paragraph.seq)
        )
    ).scalars()
    assert [(p.id, p.chapter_id, p.seq, p.text, p.norm) for p in rows] == [
        (p.id, p.chapter_id, p.seq, p.text, p.norm) for p in parsed.paragraphs
    ]
    pages = (
        await db_session.execute(
            select(PageMap.page, PageMap.first_seq).order_by(PageMap.first_seq)
        )
    ).all()
    assert [tuple(row) for row in pages] == [(p.label, p.first_seq) for p in parsed.pages]


async def test_the_original_epub_is_stored_by_key(
    db_session: AsyncSession, storage: LocalStorage, tmp_path: Path
) -> None:
    data = book_epub()
    result = await ingest(data, db_session, storage)
    key = f"epubs/{hashlib.sha256(data).hexdigest()}.epub"
    assert result.epub_key == key
    assert await storage.get(key) == data

    # No host path anywhere in the book's rows.
    book_json = await db_session.execute(
        text("SELECT to_jsonb(books)::text FROM books WHERE id = :id"), {"id": result.book_id}
    )
    assert str(tmp_path) not in book_json.scalar_one()
    assert not result.epub_key.startswith("/")


async def test_the_database_rejects_an_absolute_epub_key(db_session: AsyncSession) -> None:
    db_session.add(
        Book(
            id="bk_absolute",
            title="T",
            word_count=0,
            status=BookStatus.PROCESSING,
            source_sha256="0" * 64,
            epub_key="/Users/someone/book.epub",
            normalization_version=1,
            parse_report={},
        )
    )
    with pytest.raises(IntegrityError, match="ck_books_epub_key_is_relative"):
        await db_session.flush()


async def test_skip_canon_marks_the_book_ready(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    result = await ingest(book_epub(), db_session, storage, skip_canon=True)
    assert result.status is BookStatus.READY
    assert (await db_session.get_one(Book, result.book_id)).status is BookStatus.READY


@pytest.mark.parametrize("env", [Environment.STAGING, Environment.PRODUCTION])
async def test_skip_canon_is_refused_outside_local_and_test(
    db_session: AsyncSession, storage: LocalStorage, tmp_path: Path, env: Environment
) -> None:
    with pytest.raises(IngestRefusedError, match="only allowed when BOOKAPP_ENV is local or test"):
        await ingest(book_epub(), db_session, storage, env=env, skip_canon=True)
    assert await count(db_session, Book) == 0
    assert stored_files(tmp_path) == []


async def test_the_same_file_twice_is_refused(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    data = book_epub()
    first = await ingest(data, db_session, storage)
    with pytest.raises(IngestRefusedError, match=f"already in the catalog as {first.book_id}"):
        await ingest(data, db_session, storage)
    assert await count(db_session, Book) == 1
    assert await storage.exists(first.epub_key)  # the first book's EPUB is untouched


async def test_a_second_file_with_the_same_isbn_is_refused(
    db_session: AsyncSession, storage: LocalStorage, tmp_path: Path
) -> None:
    first = await ingest(book_epub("a", isbn="0306406152"), db_session, storage)
    with pytest.raises(IngestRefusedError, match=f"ISBN 0306406152 is already .* {first.book_id}"):
        await ingest(book_epub("b", isbn="0306406152"), db_session, storage)
    assert await count(db_session, Book) == 1
    assert len(stored_files(tmp_path)) == 1


async def test_books_without_an_isbn_dont_collide(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    await ingest(book_epub("a"), db_session, storage)
    await ingest(book_epub("b"), db_session, storage)
    assert await count(db_session, Book) == 2


async def test_a_failed_self_check_writes_nothing(
    db_session: AsyncSession, storage: LocalStorage, tmp_path: Path
) -> None:
    tiny = build_epub([Doc("one.xhtml", "<p>Too short.</p>")], [("1", "one.xhtml")])
    with pytest.raises(IngestRefusedError, match="self-check failed: only 2 words") as refused:
        await ingest(tiny, db_session, storage)
    assert refused.value.report is not None
    assert refused.value.report.problems == ("only 2 words of story text",)
    assert await count(db_session, Book) == 0
    assert stored_files(tmp_path) == []


async def test_a_file_that_isnt_an_epub_is_refused(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    with pytest.raises(IngestRefusedError, match="not a readable EPUB"):
        await ingest(b"not a zip file", db_session, storage)


async def test_a_book_without_a_title_is_refused(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    with pytest.raises(IngestRefusedError, match="no title"):
        await ingest(book_epub(title=None), db_session, storage)


async def test_a_database_failure_removes_the_stored_epub(
    db_session: AsyncSession,
    storage: LocalStorage,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def broken_write(*args: object) -> None:
        raise RuntimeError("connection lost")

    monkeypatch.setattr(pipeline.ingest, "_write", broken_write)
    with pytest.raises(RuntimeError, match="connection lost"):
        await ingest(book_epub(), db_session, storage)
    assert stored_files(tmp_path) == []
    assert await count(db_session, Book) == 0


async def test_losing_a_race_to_add_the_same_file_keeps_the_winners_epub(
    db_session: AsyncSession, storage: LocalStorage, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = book_epub()
    winner = await ingest(data, db_session, storage)
    # Replay the loser's view: it checked before the winner committed and stored its own copy.
    await storage.delete(winner.epub_key)

    async def nothing_found(*args: object) -> None:
        return None

    monkeypatch.setattr(pipeline.ingest, "_find", nothing_found)
    with pytest.raises(IngestRefusedError, match="added to the catalog while this run"):
        await ingest(data, db_session, storage)
    assert await storage.exists(winner.epub_key)
    assert await count(db_session, Book) == 1


def test_epub_keys_are_content_addressed() -> None:
    assert epub_key("ab" * 32) == f"epubs/{'ab' * 32}.epub"


@pytest.mark.parametrize("name", ["Twisted_Love.epub", "Dante's_Inferno-Dante_Alighieri.epub"])
async def test_real_books(
    db_session: AsyncSession, storage: LocalStorage, name: str
) -> None:  # local only: EPUBs are gitignored
    path = REPO_ROOT / name
    if not path.exists():
        pytest.skip(f"{name} isn't in the repo root (local-only test)")
    result = await ingest(path.read_bytes(), db_session, storage, skip_canon=True)
    report = result.report
    assert await count(db_session, Chapter, result.book_id) == report.chapter_count
    assert await count(db_session, Paragraph, result.book_id) == report.paragraph_count
    assert await count(db_session, PageMap, result.book_id) == report.page_count
