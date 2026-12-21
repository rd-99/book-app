"""Bring your own book (PRODUCT.md §7 "Where books come from"; §12 "API surface": Import).

A reader uploads an EPUB they have, and it becomes a book only they can see, in their library.
A file we can't use is refused with one plain reason, never the parser's report, and nothing of
it is kept.
"""

import logging
from enum import StrEnum

from fastapi import APIRouter, Request, Response, status
from fastapi.exceptions import HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as FormError
from starlette.types import Message

from app.dependencies import EpubsDep, ImagesDep, MatcherDep, ReaderDep, SessionDep, SettingsDep
from app.routers.errors import NOT_FOUND
from db import BookStatus
from pipeline.books import UnknownBookError
from pipeline.imports import delete_import, import_epub
from pipeline.ingest import IngestRefusedError, Refusal

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["import"])

FILE_FIELD = "file"
# What a multipart body adds around the file: its boundaries and the part's headers.
_FORM_OVERHEAD_BYTES = 64 * 1024

# Written by hand: the body is read here, under the size limit, and not by FastAPI.
_UPLOAD = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": [FILE_FIELD],
                    "properties": {
                        FILE_FIELD: {
                            "type": "string",
                            "format": "binary",
                            "description": "The EPUB file",
                        }
                    },
                }
            }
        },
    }
}


class ImportRefusal(StrEnum):
    NOT_EPUB = "not_epub"
    TOO_LARGE = "too_large"
    ENCRYPTED = "encrypted"
    UNREADABLE = "unreadable"


_MESSAGES = {
    ImportRefusal.NOT_EPUB: "This file isn't an EPUB.",
    ImportRefusal.TOO_LARGE: "This file is too large to import.",
    ImportRefusal.ENCRYPTED: "This book is copy-protected (DRM), so it can't be read.",
    ImportRefusal.UNREADABLE: "We couldn't find chapters in this file.",
}


class ImportedBookOut(BaseModel):
    book_id: str = Field(description="In the reader's library from now on")
    status: BookStatus


class ImportRefusedOut(BaseModel):
    reason: ImportRefusal = Field(
        description="not_epub: not an EPUB file, or one too damaged to open. too_large: over "
        "the size limit. encrypted: copy-protected (DRM). unreadable: an EPUB, but no story "
        "with chapters was found in it."
    )
    detail: str = Field(description="The same, as one plain sentence")


async def _uploaded_file(request: Request, limit: int) -> bytes:
    """The bytes of the form's file, read without ever holding more than ``limit`` (and a
    little). Raises ``IngestRefusedError``."""
    too_large = IngestRefusedError(f"over {limit:,} bytes", Refusal.TOO_LARGE)
    most = limit + _FORM_OVERHEAD_BYTES
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > most:
        raise too_large
    received = 0

    async def receive() -> Message:  # what the client says about the size can't be trusted
        nonlocal received
        message = await request.receive()
        received += len(message.get("body", b""))
        if received > most:
            raise too_large
        return message

    try:
        async with Request(request.scope, receive).form(max_files=1, max_fields=1) as form:
            upload = form.get(FILE_FIELD)
            if not isinstance(upload, UploadFile):
                msg = f"the form has no file called {FILE_FIELD!r}"
                raise IngestRefusedError(msg, Refusal.NOT_EPUB)
            data = await upload.read()
    except FormError as error:  # not a form at all, or one with more in it than a file
        raise IngestRefusedError(str(error.detail), Refusal.NOT_EPUB) from error
    if len(data) > limit:
        raise too_large
    return data


@router.post(
    "/books",
    status_code=status.HTTP_201_CREATED,
    response_model=ImportedBookOut,
    responses={
        status.HTTP_200_OK: {
            "model": ImportedBookOut,
            "description": "The reader had already imported this file, or it's a book on the "
            "shelf, which is now in their library",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ImportRefusedOut,
            "description": "Refused. Nothing of the file is kept.",
        },
    },
    openapi_extra=_UPLOAD,
)
async def import_book(  # noqa: PLR0913, PLR0917 - mostly dependencies
    request: Request,
    session: SessionDep,
    reader: ReaderDep,
    settings: SettingsDep,
    epubs: EpubsDep,
    response: Response,
) -> ImportedBookOut | JSONResponse:
    """Import the reader's own EPUB. The book is theirs alone, and in their library once this
    returns: 201 with the new book, or 200 with the one this file already is."""
    try:
        data = await _uploaded_file(request, settings.max_upload_mb * 1024 * 1024)
        imported = await import_epub(data, session=session, storage=epubs, reader=reader)
    except IngestRefusedError as error:
        if error.reason is Refusal.DUPLICATE:
            raise  # import_epub answers these with the book that's there
        reason = ImportRefusal(error.reason.value)
        logger.info("Import refused (%s): %s", reason, error)
        refused = ImportRefusedOut(reason=reason, detail=_MESSAGES[reason])
        return JSONResponse(refused.model_dump(mode="json"), status.HTTP_422_UNPROCESSABLE_CONTENT)
    if not imported.created:
        response.status_code = status.HTTP_200_OK
    return ImportedBookOut(book_id=imported.book_id, status=imported.status)


@router.delete("/books/{book_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
async def delete_book(  # noqa: PLR0913, PLR0917 - mostly dependencies
    book_id: str,
    session: SessionDep,
    reader: ReaderDep,
    epubs: EpubsDep,
    images: ImagesDep,
    matcher: MatcherDep,
) -> None:
    """Delete one of the reader's imports, with its file, its images and everything else made
    from it. A book on the shelf can't be deleted: that's a 404, like any book that isn't one
    of the reader's imports."""
    try:
        await delete_import(session, reader, book_id, epubs=epubs, images=images)
    except UnknownBookError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "book not found") from None
    matcher.forget(book_id)
