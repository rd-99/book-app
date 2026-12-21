"""The reader's library and progress (PRODUCT.md §12 "API surface": ``/library``; §7 "Progress").

Progress is ``furthest_seq``, the last paragraph read (0: not started), with a label like the
Confirm card's. A PATCH is the reader's own edit, so it can move progress back; confirmed
requests only ever move it forward (``pipeline.library.advance_progress``).

A book can have its own style, used for its new images instead of the reader's default (§9
"Styles").

No accounts until sign-in comes with OAuth, so every request acts as the one built-in reader
(``app.dependencies.get_reader``).
"""

from datetime import datetime
from typing import Self

from fastapi import APIRouter, Response, status
from fastapi.exceptions import HTTPException, RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.dependencies import ReaderDep, SessionDep
from app.routers.catalog import BookSummaryOut, book_summary
from app.routers.errors import NOT_FOUND
from pipeline import library as lib
from pipeline.books import UnknownBookError
from pipeline.styles import UnknownStyleError

router = APIRouter(prefix="/v1", tags=["library"])


class LibraryBookOut(BaseModel):
    book: BookSummaryOut
    furthest_seq: int = Field(description="The last paragraph read; 0 when not started")
    progress_label: str = Field(
        description="Where that is, e.g. '12. The Masquerade · p. 214', or with no page "
        "numbers '12. The Masquerade · 40% in'; 'Not started' at 0"
    )
    style_id: str | None = Field(
        description="The style set for this book; null when it uses the reader's default"
    )
    added_at: datetime
    updated_at: datetime


class LibraryOut(BaseModel):
    books: list[LibraryBookOut] = Field(description="Most recently changed first")


class AddToLibraryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    book_id: str = Field(description="A ready book from the catalog, e.g. bk_7f3k9q2m4x")


class BookStyle(BaseModel):
    """An object, not a bare ID: the app's generated client leaves nulls out of what it sends, so
    "no style" has to look different from "don't change the style"."""

    model_config = ConfigDict(extra="forbid")

    style_id: str | None = Field(
        default=None,
        description="A preset or one of the reader's own; without one, the reader's default",
    )


class LibraryBookUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    furthest_seq: int | None = Field(
        default=None,
        ge=0,
        description="The last paragraph read, back or forward; 0 for not started",
    )
    style: BookStyle | None = Field(
        default=None, description="The style for this book's new images. {} removes it."
    )

    @model_validator(mode="after")
    def _changes_something(self) -> Self:
        if self.furthest_seq is None and self.style is None:
            msg = "nothing to change: send furthest_seq, style or both"
            raise ValueError(msg)
        return self


def _out(entry: lib.Entry) -> LibraryBookOut:
    return LibraryBookOut(
        book=book_summary(entry.book),
        furthest_seq=entry.furthest_seq,
        progress_label=entry.progress_label,
        style_id=entry.style_id,
        added_at=entry.added_at,
        updated_at=entry.updated_at,
    )


@router.get("/library")
async def list_library(session: SessionDep, reader: ReaderDep) -> LibraryOut:
    """The reader's books and how far they've got in each."""
    return LibraryOut(books=[_out(entry) for entry in await lib.library(session, reader)])


@router.post(
    "/library",
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_200_OK: {"model": LibraryBookOut, "description": "Already in the library"},
        **NOT_FOUND,
    },
)
async def add_to_library(
    body: AddToLibraryRequest, session: SessionDep, reader: ReaderDep, response: Response
) -> LibraryBookOut:
    """Add a book to the reader's library, not started. 201 when added; 200 when it was there
    already, unchanged."""
    try:
        entry, added = await lib.add_to_library(session, reader, body.book_id)
    except UnknownBookError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "book not found") from None
    await session.commit()
    if not added:
        response.status_code = status.HTTP_200_OK
    return _out(entry)


@router.patch("/library/{book_id}", responses=NOT_FOUND)
async def update_library_book(
    book_id: str, body: LibraryBookUpdate, session: SessionDep, reader: ReaderDep
) -> LibraryBookOut:
    """Set how far the reader has got, including moving it back to fix a mistaken confirmation,
    or the book's own style. What isn't sent stays as it is; if one part is refused, neither
    changes."""
    try:
        if body.furthest_seq is not None:
            await lib.set_progress(session, reader, book_id, body.furthest_seq)
        if body.style is not None:
            await lib.set_style(session, reader, book_id, body.style.style_id)
        entry = await lib.library_entry(session, reader, book_id)
    except lib.NotInLibraryError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "book not in the library") from None
    except UnknownStyleError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "style not found") from None
    except lib.SeqOutOfRangeError:
        error = {
            "type": "value_error",
            "loc": ("body", "furthest_seq"),
            "msg": "not a position in this book",
            "input": body.furthest_seq,
        }
        raise RequestValidationError([error]) from None
    await session.commit()
    return _out(entry)
