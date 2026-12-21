"""Catalog search and book details (PRODUCT.md §12 "API surface": ``/catalog``; §7 "Editions").

Only ready books are listed or shown: the public shelf and the reader's own imports. A book's
details are its title, authors, word count, which print edition its pages match and its chapters'
TOC titles: never book text (§12 licensing boundary).
"""

from typing import Annotated

from fastapi import APIRouter, Query, status
from fastapi.exceptions import HTTPException
from pydantic import BaseModel, Field

from app.dependencies import ReaderDep, SessionDep
from app.routers.errors import NOT_FOUND
from app.routers.locate import ChapterOut
from db import Book
from pipeline import library as lib
from pipeline.render import UnknownBookError

router = APIRouter(prefix="/v1", tags=["catalog"])


class BookSummaryOut(BaseModel):
    id: str
    title: str
    authors: list[str]
    pages: str | None = Field(
        description="Which print edition page numbers match, e.g. 'Pages match the 2023 "
        "Hardcover'. None when the book has no page numbers, so page entry is hidden."
    )


class CatalogOut(BaseModel):
    books: list[BookSummaryOut] = Field(description=f"At most {lib.SEARCH_LIMIT}, by title")


class BookOut(BookSummaryOut):
    word_count: int
    chapters: list[ChapterOut] = Field(description="Reading order, with their TOC titles")


def book_summary(book: Book) -> BookSummaryOut:
    return BookSummaryOut(
        id=book.id,
        title=book.title,
        authors=book.authors,
        pages=lib.page_source_label(book.page_source),
    )


@router.get("/catalog")
async def search_catalog(
    q: Annotated[
        str,
        Query(min_length=2, max_length=200, description="Words from the title or an author"),
    ],
    session: SessionDep,
    reader: ReaderDep,
) -> CatalogOut:
    """Find books to read by title or author, on the shelf and among the reader's own imports.
    Lists only books that are ready."""
    books = await lib.search_catalog(session, reader, q)
    return CatalogOut(books=[book_summary(book) for book in books])


@router.get("/books/{book_id}", responses=NOT_FOUND)
async def get_book(book_id: str, session: SessionDep, reader: ReaderDep) -> BookOut:
    """A book's details and chapter list. No book text."""
    try:
        details = await lib.book_details(session, reader, book_id)
    except UnknownBookError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "book not found") from None
    return BookOut(
        **book_summary(details.book).model_dump(),
        word_count=details.book.word_count,
        chapters=[
            ChapterOut(id=chapter.id, order=chapter.order, title=chapter.title)
            for chapter in details.chapters
        ],
    )
