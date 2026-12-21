"""Locate (PRODUCT.md §12 "API surface": ``/books/{book}/locate``; §7 "Resolving a position").

The reader says where they are; the answer is the place to confirm, or two or three to choose
from. A place is a position, a label, its chapter and its page: never book text (§12 licensing
boundary). Locating doesn't move the reader's progress; confirming a place does.

A reader can locate in the public shelf's books and in their own imports. A stored request
isn't tied to its reader yet.
"""

from typing import Self

from fastapi import APIRouter, status
from fastapi.exceptions import HTTPException, RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.dependencies import MatcherDep, ReaderDep, SessionDep
from app.routers.errors import NOT_FOUND
from db import PositionInput
from pipeline.locate import (
    MAX_FOOTER_LENGTH,
    MAX_TEXT_LENGTH,
    ChapterPoint,
    NoPageListError,
    Place,
    UnknownChapterError,
    UnknownPageError,
    Where,
    locate,
)
from pipeline.matcher import Confidence
from pipeline.render import UnknownBookError

router = APIRouter(prefix="/v1", tags=["locate"])


class LocateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input: PositionInput = Field(
        description="photo and phrase are matched to the book's text; page and chapter are "
        "looked up"
    )
    text: str | None = Field(
        default=None,
        max_length=MAX_TEXT_LENGTH,
        description="photo: the text read off the page, with its line breaks intact. "
        "phrase: at least 5 words as typed. page: the page number, e.g. '214' or 'xii'.",
    )
    footer_hint: str | None = Field(
        default=None,
        max_length=MAX_FOOTER_LENGTH,
        description="photo only: a Kindle screenshot's footer, e.g. 'Location 2345' or '42%'",
    )
    chapter_id: str | None = Field(default=None, description="chapter only: e.g. c12")
    point: ChapterPoint | None = Field(
        default=None, description="chapter only: how far into the chapter"
    )

    @model_validator(mode="after")
    def _has_what_its_input_needs(self) -> Self:
        if self.input is PositionInput.CHAPTER:
            if self.chapter_id is None or self.point is None:
                msg = "chapter input needs chapter_id and point"
                raise ValueError(msg)
        elif not (self.text and self.text.strip()):
            msg = f"{self.input} input needs text"
            raise ValueError(msg)
        return self


class ChapterOut(BaseModel):
    id: str
    order: int = Field(description="1 for the book's first chapter, prologues included")
    title: str | None = Field(description="The table of contents' title, as written")


class CandidateOut(BaseModel):
    seq: int = Field(description="The position to confirm, and the cutoff of a render made there")
    label: str = Field(description="For the Confirm card, e.g. '12. The Masquerade · p. 214'")
    chapter: ChapterOut
    page: str | None = Field(description="The print page, when the book has page numbers")


class LocateOut(BaseModel):
    request_id: str
    confidence: Confidence = Field(
        description="high: one candidate to confirm. medium: candidates to choose from. "
        "low: none; ask for a retake or another way in."
    )
    candidates: list[CandidateOut] = Field(description="Best first; empty when confidence is low")


def _candidate(place: Place) -> CandidateOut:
    return CandidateOut(
        seq=place.seq,
        label=place.label,
        chapter=ChapterOut(
            id=place.chapter_id, order=place.chapter_order, title=place.chapter_title
        ),
        page=place.page,
    )


def _invalid(field: str, message: str, value: object) -> RequestValidationError:
    error = {"type": "value_error", "loc": ("body", field), "msg": message, "input": value}
    return RequestValidationError([error])


@router.post("/books/{book_id}/locate", responses=NOT_FOUND)
async def locate_position(
    book_id: str, body: LocateRequest, session: SessionDep, matcher: MatcherDep, reader: ReaderDep
) -> LocateOut:
    """Find where the reader is in the book, from text off the page, a typed phrase, a page
    number, or a chapter and how far into it. Doesn't move their progress."""
    where = Where(
        input=body.input,
        text=body.text or "",
        footer_hint=body.footer_hint,
        chapter_id=body.chapter_id,
        point=body.point,
    )
    try:
        located = await locate(session, matcher, reader, book_id, where)
    except UnknownBookError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "book not found") from None
    except NoPageListError:
        raise _invalid("input", "this book has no page numbers", body.input) from None
    except UnknownPageError:
        raise _invalid("text", "not a page in this book", body.text) from None
    except UnknownChapterError:
        raise _invalid("chapter_id", "not a chapter in this book", body.chapter_id) from None
    return LocateOut(
        request_id=located.request_id,
        confidence=located.band,
        candidates=[_candidate(place) for place in located.places],
    )
