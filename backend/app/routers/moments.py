"""A reader's Moments (PRODUCT.md §12 "API surface": Moments; §11 "Screens").

A Moment is a place in a book the reader has images of. It's made when they ask for an image
(``POST /renders``), and listed once the first one is done. A reader only ever sees their own.
"""

from datetime import datetime
from typing import Self

from fastapi import APIRouter, status
from fastapi.exceptions import HTTPException, RequestValidationError
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.dependencies import ReaderDep, SessionDep, SettingsDep
from app.routers.errors import NOT_FOUND
from app.routers.locate import ChapterOut
from app.routers.renders import image_url
from app.settings import Settings
from pipeline import moments as pipeline
from pipeline.books import UnknownBookError

router = APIRouter(prefix="/v1", tags=["moments"])


class MomentImageOut(BaseModel):
    render_id: str
    style_id: str
    tweak: str | None = Field(description="As used: lowercased, whitespace collapsed")
    variant: int = Field(description="0 for the first image; Regenerate adds 1, 2, …")
    image_url: str
    drawn_at: datetime = Field(description="When the reader first had it")


class MomentOut(BaseModel):
    id: str = Field(description="e.g. mo_7f3k9q2m4x")
    book_id: str
    seq: int = Field(description="The position its images were asked for at")
    label: str = Field(description="Where that is, e.g. '12. The Masquerade · p. 214'")
    chapter: ChapterOut
    page: str | None = Field(description="The print page, when the book has page numbers")
    favorite: bool
    shown_render_id: str = Field(
        description="The image that stands for it: the reader's choice, or else its first"
    )
    images: list[MomentImageOut] = Field(description="Finished ones, oldest first; never empty")


class MomentsOut(BaseModel):
    moments: list[MomentOut] = Field(description="In the order of the story")


class MomentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    favorite: bool | None = None
    shown_render_id: str | None = Field(
        default=None, description="One of the Moment's images, to stand for it"
    )

    @model_validator(mode="after")
    def _changes_something(self) -> Self:
        if self.favorite is None and self.shown_render_id is None:
            msg = "nothing to change: send favorite, shown_render_id or both"
            raise ValueError(msg)
        return self


def _out(found: pipeline.ReaderMoment, settings: Settings) -> MomentOut:
    place = found.place
    return MomentOut(
        id=found.moment.id,
        book_id=found.moment.book_id,
        seq=place.seq,
        label=place.label,
        chapter=ChapterOut(
            id=place.chapter_id, order=place.chapter_order, title=place.chapter_title
        ),
        page=place.page,
        favorite=found.moment.favorite,
        shown_render_id=found.shown_render_id,
        images=[
            MomentImageOut(
                render_id=image.render.id,
                style_id=image.render.style_id,
                tweak=image.render.tweak,
                variant=image.render.variant,
                image_url=url,
                drawn_at=image.drawn_at,
            )
            for image in found.images
            if (url := image_url(image.render, settings)) is not None
        ],
    )


@router.get("/books/{book_id}/moments", responses=NOT_FOUND)
async def list_moments(
    book_id: str, session: SessionDep, reader: ReaderDep, settings: SettingsDep
) -> MomentsOut:
    """The places in this book the reader has images of, each with its images."""
    try:
        found = await pipeline.moments(session, reader, book_id)
    except UnknownBookError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "book not found") from None
    return MomentsOut(moments=[_out(moment, settings) for moment in found])


@router.patch("/moments/{moment_id}", responses=NOT_FOUND)
async def update_moment(
    moment_id: str,
    body: MomentUpdate,
    session: SessionDep,
    reader: ReaderDep,
    settings: SettingsDep,
) -> MomentOut:
    """Make a Moment a favorite or not, or choose the image that stands for it. What isn't sent
    stays as it is; if one part is refused, neither changes."""
    try:
        moment = await pipeline.update_moment(
            session,
            reader,
            moment_id,
            favorite=body.favorite,
            shown_render_id=body.shown_render_id,
        )
    except pipeline.UnknownMomentError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "moment not found") from None
    except pipeline.NotInMomentError:
        error = {
            "type": "value_error",
            "loc": ("body", "shown_render_id"),
            "msg": "not one of this moment's images",
            "input": body.shown_render_id,
        }
        raise RequestValidationError([error]) from None
    await session.commit()
    return _out(moment, settings)
