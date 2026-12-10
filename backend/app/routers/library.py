"""The reader's library and progress (PRODUCT.md §12 "API surface": ``/library``; §7 "Progress").

Progress is ``furthest_seq``, the last paragraph read (0: not started), with a label like the
Confirm card's. A PATCH is the reader's own edit, so it can move progress back; confirmed
requests only ever move it forward (``pipeline.library.advance_progress``).

No accounts until sign-in comes with OAuth, so every request acts as the one built-in reader
(``app.dependencies.get_reader``).
"""

from datetime import datetime

from fastapi import APIRouter, Response, status
from fastapi.exceptions import HTTPException, RequestValidationError
from pydantic import BaseModel, ConfigDict, Field

from app.dependencies import ReaderDep, SessionDep
from app.routers.catalog import BookSummaryOut, book_summary
from app.routers.errors import NOT_FOUND
from pipeline import library as lib
from pipeline.render import UnknownBookError

router = APIRouter(prefix="/v1", tags=["library"])


class LibraryBookOut(BaseModel):
    book: BookSummaryOut
    furthest_seq: int = Field(description="The last paragraph read; 0 when not started")
    progress_label: str = Field(
        description="Where that is, e.g. '12. The Masquerade · p. 214', or with no page "
        "numbers '12. The Masquerade · 40% in'; 'Not started' at 0"
    )
    added_at: datetime
    updated_at: datetime


class LibraryOut(BaseModel):
    books: list[LibraryBookOut] = Field(description="Most recently changed first")


class AddToLibraryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    book_id: str = Field(description="A ready book from the catalog, e.g. bk_7f3k9q2m4x")


class ProgressUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    furthest_seq: int = Field(
        ge=0, description="The last paragraph read, back or forward; 0 for not started"
    )


def _out(entry: lib.Entry) -> LibraryBookOut:
    return LibraryBookOut(
        book=book_summary(entry.book),
        furthest_seq=entry.furthest_seq,
        progress_label=entry.progress_label,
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
    book_id: str, body: ProgressUpdate, session: SessionDep, reader: ReaderDep
) -> LibraryBookOut:
    """Set how far the reader has got, including moving it back to fix a mistaken
    confirmation."""
    try:
        entry = await lib.set_progress(session, reader, book_id, body.furthest_seq)
    except lib.NotInLibraryError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "book not in the library") from None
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
