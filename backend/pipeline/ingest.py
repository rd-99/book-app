"""Adding a book to the catalog (PRODUCT.md §7 "Ingestion pipeline", §12 "Ingestion").

Store the original EPUB, parse it, and write the Book, Chapter, Paragraph and PageMap rows and
the book's shingle index (for the matcher, §7 "Resolving a position") in one transaction. On the
simple path (§8) there's no canon to wait for, so a book is ``ready`` as soon as its rows commit.
"""

import asyncio
import dataclasses
import hashlib
from dataclasses import dataclass

from sqlalchemy import ColumnElement, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.storage import Bucket, Storage
from db import Book, BookStatus, Chapter, PageMap, Paragraph, ShingleIndex
from db.ids import new_id
from pipeline.epub import EpubError, ParsedBook, ParseReport, parse_epub
from pipeline.normalize import NORMALIZATION_VERSION
from pipeline.shingles import SHINGLE_SIZE, book_words, build_shingles

EPUB_CONTENT_TYPE = "application/epub+zip"


class IngestRefusedError(Exception):
    """The book was not added, and nothing was written. ``report`` is set when it was parsed."""

    def __init__(self, message: str, *, report: ParseReport | None = None) -> None:
        super().__init__(message)
        self.report = report


@dataclass(frozen=True, slots=True)
class IngestResult:
    book_id: str
    status: BookStatus
    title: str
    authors: tuple[str, ...]
    epub_key: str
    report: ParseReport


def new_book_id() -> str:
    return new_id("bk")


def epub_key(sha256: str) -> str:
    """Content-addressed, so storing the same file twice is one object."""
    return f"epubs/{sha256}.epub"


async def ingest_epub(
    data: bytes,
    *,
    session: AsyncSession,
    storage: Storage,
) -> IngestResult:
    """Add the EPUB in ``data`` to the catalog and commit. Raises ``IngestRefusedError``."""
    if storage.bucket is not Bucket.PRIVATE:
        msg = "original EPUBs go in the private bucket"
        raise ValueError(msg)

    sha256 = hashlib.sha256(data).hexdigest()
    if existing := await _find(session, Book.source_sha256 == sha256):
        msg = f"this file is already in the catalog as {_describe(existing)}"
        raise IngestRefusedError(msg)

    try:
        parsed = await asyncio.to_thread(parse_epub, data)  # CPU-bound: keep the loop free
    except EpubError as error:
        msg = f"not a readable EPUB: {error}"
        raise IngestRefusedError(msg) from error
    title = _check(parsed)
    if parsed.isbn and (existing := await _find(session, Book.isbn == parsed.isbn)):
        msg = (
            f"ISBN {parsed.isbn} is already in the catalog as {_describe(existing)}; "
            "replacing a book's EPUB isn't supported yet"
        )
        raise IngestRefusedError(msg, report=parsed.report)

    key = epub_key(sha256)
    stored_now = not await storage.exists(key)
    if stored_now:
        await storage.put(key, data, content_type=EPUB_CONTENT_TYPE)
    book = Book(
        id=new_book_id(),
        title=title,
        authors=list(parsed.authors),
        isbn=parsed.isbn,
        language=parsed.language,
        page_source=parsed.page_source,
        word_count=parsed.report.word_count,
        status=BookStatus.READY,  # no canon on the simple path (PRODUCT.md §12)
        source_sha256=sha256,
        epub_key=key,
        normalization_version=NORMALIZATION_VERSION,
        parse_report=dataclasses.asdict(parsed.report),
    )
    # CPU-bound like parsing: hash every 5-word run of the book.
    shingles = await asyncio.to_thread(_shingles, parsed)
    try:
        await _write(session, book, parsed, shingles)
    except BaseException as error:
        await session.rollback()
        conflict = _conflict(error)
        # The same file committed by another run shares our key: leave its EPUB in place.
        if stored_now and conflict != "uq_books_source_sha256":
            await storage.delete(key)
        if conflict:
            msg = "this file or its ISBN was added to the catalog while this run was in progress"
            raise IngestRefusedError(msg, report=parsed.report) from error
        raise
    return IngestResult(
        book_id=book.id,
        status=book.status,
        title=title,
        authors=parsed.authors,
        epub_key=key,
        report=parsed.report,
    )


def _check(parsed: ParsedBook) -> str:
    """The book's title, if the book may be added."""
    report = parsed.report
    if not report.ok:
        msg = "the parser self-check failed: " + "; ".join(report.problems)
        raise IngestRefusedError(msg, report=report)
    if not parsed.title:
        msg = "the EPUB has no title (dc:title)"
        raise IngestRefusedError(msg, report=report)
    return parsed.title


async def _find(session: AsyncSession, condition: ColumnElement[bool]) -> Book | None:
    return (await session.execute(select(Book).where(condition))).scalar_one_or_none()


def _describe(book: Book) -> str:
    return f"{book.id} ({book.title!r}, {book.status})"


def _conflict(error: BaseException) -> str | None:
    """The unique constraint a concurrent run won, if that's what ``error`` is."""
    if isinstance(error, IntegrityError):
        for name in ("uq_books_source_sha256", "uq_books_isbn"):
            if name in str(error.orig):
                return name
    return None


def _shingles(parsed: ParsedBook) -> tuple[bytes, bytes]:
    words, _ = book_words(paragraph.norm for paragraph in parsed.paragraphs)
    return build_shingles(words).pack()


async def _write(
    session: AsyncSession, book: Book, parsed: ParsedBook, shingles: tuple[bytes, bytes]
) -> None:
    session.add(book)
    await session.flush()
    book_id = book.id
    # Bulk inserts: one executemany per table, not one ORM object per paragraph.
    await session.execute(
        insert(Chapter),
        [
            {
                "book_id": book_id,
                "id": chapter.id,
                "order": chapter.order,
                "title": chapter.title,
                "first_seq": chapter.first_seq,
                "last_seq": chapter.last_seq,
            }
            for chapter in parsed.chapters
        ],
    )
    await session.execute(
        insert(Paragraph),
        [
            {
                "book_id": book_id,
                "id": paragraph.id,
                "chapter_id": paragraph.chapter_id,
                "seq": paragraph.seq,
                "text": paragraph.text,
                "norm": paragraph.norm,
                "scene_break_before": paragraph.scene_break_before,
            }
            for paragraph in parsed.paragraphs
        ],
    )
    if parsed.pages:
        await session.execute(
            insert(PageMap),
            [
                {"book_id": book_id, "page": page.label, "first_seq": page.first_seq}
                for page in parsed.pages
            ],
        )
    hashes, positions = shingles
    session.add(
        ShingleIndex(
            book_id=book_id,
            shingle_size=SHINGLE_SIZE,
            normalization_version=NORMALIZATION_VERSION,
            hashes=hashes,
            positions=positions,
        )
    )
    await session.commit()
