"""Adding a book to the catalog (PRODUCT.md §7 "Ingestion pipeline", §12 "Ingestion").

Store the original EPUB, parse it, and write the Book, Chapter, Paragraph and PageMap rows in
one transaction. Canon extraction (§8) comes later; until then a book stays ``processing`` unless
``skip_canon`` marks it ``ready`` (local and test only).
"""

import asyncio
import dataclasses
import hashlib
import secrets
from dataclasses import dataclass

from sqlalchemy import ColumnElement, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.storage import Bucket, Storage
from app.settings import Environment
from db import Book, BookStatus, Chapter, PageMap, Paragraph
from pipeline.epub import EpubError, ParsedBook, ParseReport, parse_epub
from pipeline.normalize import NORMALIZATION_VERSION

EPUB_CONTENT_TYPE = "application/epub+zip"
SKIP_CANON_ENVS = frozenset({Environment.LOCAL, Environment.TEST})
# Crockford base32: lowercase, no i/l/o/u, so IDs are easy to read and type.
_ID_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
_ID_LENGTH = 10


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
    return "bk_" + "".join(secrets.choice(_ID_ALPHABET) for _ in range(_ID_LENGTH))


def epub_key(sha256: str) -> str:
    """Content-addressed, so storing the same file twice is one object."""
    return f"epubs/{sha256}.epub"


async def ingest_epub(
    data: bytes,
    *,
    session: AsyncSession,
    storage: Storage,
    env: Environment,
    skip_canon: bool = False,
) -> IngestResult:
    """Add the EPUB in ``data`` to the catalog and commit. Raises ``IngestRefusedError``."""
    if storage.bucket is not Bucket.PRIVATE:
        msg = "original EPUBs go in the private bucket"
        raise ValueError(msg)
    if skip_canon and env not in SKIP_CANON_ENVS:
        msg = f"--skip-canon is only allowed when BOOKAPP_ENV is local or test (it is {env})"
        raise IngestRefusedError(msg)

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
        status=BookStatus.READY if skip_canon else BookStatus.PROCESSING,
        source_sha256=sha256,
        epub_key=key,
        normalization_version=NORMALIZATION_VERSION,
        parse_report=dataclasses.asdict(parsed.report),
    )
    try:
        await _write(session, book, parsed)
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


async def _write(session: AsyncSession, book: Book, parsed: ParsedBook) -> None:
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
    await session.commit()
