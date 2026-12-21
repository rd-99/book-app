"""Bring your own book (PRODUCT.md §7 "Where books come from", §12 "Ingestion").

A reader imports an EPUB they have. It's parsed and checked like a shelf book, belongs to them
alone, and goes into their library. They can delete it again, with everything made from it.
"""

import hashlib
import logging
from dataclasses import dataclass

from sqlalchemy import delete, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.storage import Bucket, Storage
from db import Book, BookStatus, Ownership, Render
from pipeline.books import UnknownBookError, visible_to
from pipeline.ingest import IngestRefusedError, Refusal, ingest_epub
from pipeline.library import add_to_library

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Imported:
    book_id: str
    status: BookStatus
    created: bool  # False when the reader's library had, or the shelf has, this very file


async def import_epub(
    data: bytes, *, session: AsyncSession, storage: Storage, reader: str
) -> Imported:
    """Make the EPUB in ``data`` one of ``reader``'s books. Commits.

    - A file they imported before gives the book they have.
    - A file that's on the shelf gives the shelf's book, added to their library: no copy.

    Raises ``IngestRefusedError`` with the reason; nothing is kept from a refused file.
    """
    sha256 = hashlib.sha256(data).hexdigest()
    if existing := await _same_file(session, reader, sha256):
        return existing
    try:
        result = await ingest_epub(data, session=session, storage=storage, owner=reader)
    except IngestRefusedError as error:
        # The same upload sent twice at once: the other request made the book.
        if error.reason is Refusal.DUPLICATE and (
            existing := await _same_file(session, reader, sha256)
        ):
            return existing
        raise
    logger.info("%s imported as %s", reader, result.book_id)  # IDs only: never the title
    return Imported(result.book_id, result.status, created=True)


async def _same_file(session: AsyncSession, reader: str, sha256: str) -> Imported | None:
    """The book ``reader`` can see that was made from this file, now in their library. Their
    own comes before the shelf's."""
    book = await session.scalar(
        select(Book)
        .where(Book.source_sha256 == sha256, visible_to(reader))
        .order_by(Book.ownership.desc())  # "private" before "public"
        .limit(1)
    )
    if book is None:
        return None
    await add_to_library(session, reader, book.id)
    await session.commit()
    return Imported(book.id, book.status, created=False)


async def delete_import(
    session: AsyncSession, reader: str, book_id: str, *, epubs: Storage, images: Storage
) -> None:
    """Delete one of ``reader``'s own books: its rows (text, library entries, position requests,
    renders and their cost records), its images and its file. Commits.

    Raises ``UnknownBookError`` for anything else, a shelf book included."""
    if epubs.bucket is not Bucket.PRIVATE or images.bucket is not Bucket.IMAGES:
        msg = "EPUBs are in the private bucket and renders in the images bucket"
        raise ValueError(msg)
    book = await session.scalar(
        select(Book)
        .where(Book.id == book_id, Book.ownership == Ownership.PRIVATE, Book.owner_id == reader)
        .with_for_update()
    )
    if book is None:
        raise UnknownBookError(book_id)
    epub_key = book.epub_key
    image_keys = await session.scalars(
        select(Render.image_key).where(Render.book_id == book_id, Render.image_key.is_not(None))
    )
    drawn = [key for key in image_keys if key is not None]
    # The file is stored under its hash, so another reader's copy of this book shares it.
    shared = await session.scalar(
        select(exists().where(Book.epub_key == epub_key, Book.id != book_id))
    )
    await session.execute(delete(Book).where(Book.id == book_id))  # everything else cascades
    await session.commit()
    # Files go last: if this stops halfway, what's left is files nothing points to, at names
    # nobody can guess, and never rows that point to missing files.
    for key in drawn:  # a render's key includes its book, so no other book shares an image
        await images.delete(key)
    if not shared:
        await epubs.delete(epub_key)
    logger.info("%s deleted %s", reader, book_id)
