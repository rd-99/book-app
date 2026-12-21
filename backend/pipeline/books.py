"""Who can see a book (PRODUCT.md §7 "Where books come from").

A reader sees the public shelf and their own imports, once ready. Every route that takes a book
or a render goes through here, and a book the reader can't see is answered like one that doesn't
exist. The CLI and the workers act for the server and aren't readers: they don't ask.
"""

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from db import Book, BookStatus, Ownership


class UnknownBookError(LookupError):
    """No ready book has this ID, as far as this reader can see."""


def visible_to(reader: str) -> ColumnElement[bool]:
    """The condition on ``Book`` for the books ``reader`` can see."""
    mine = and_(Book.ownership == Ownership.PRIVATE, Book.owner_id == reader)
    return and_(Book.status == BookStatus.READY, or_(Book.ownership == Ownership.PUBLIC, mine))


async def visible_book(session: AsyncSession, reader: str, book_id: str) -> Book:
    """Raises ``UnknownBookError``."""
    book = await session.scalar(select(Book).where(Book.id == book_id, visible_to(reader)))
    if book is None:
        raise UnknownBookError(book_id)
    return book
