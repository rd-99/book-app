"""Renders (PRODUCT.md §12 "API surface": ``/renders``).

A render is queued here and drawn by the render worker. Responses carry IDs, inputs, status and
the image URL: never the image prompt or any book text (§12 licensing boundary).

A reader can ask for renders of the public shelf's books and of their own imports, in a preset
style or one of their own, at any position in the book for now. The text window still never reads
past ``seq`` (§8).
"""

from fastapi import APIRouter, Response, status
from fastapi.exceptions import HTTPException, RequestValidationError
from pydantic import BaseModel, ConfigDict, Field

from app.dependencies import ModelsDep, ReaderDep, SessionDep, SettingsDep
from app.routers.errors import NOT_FOUND
from app.settings import Settings
from db import Render, RenderStatus
from pipeline.books import visible_book
from pipeline.moments import keep_render
from pipeline.push import notify_when_ready
from pipeline.render import (
    MAX_TWEAK_LENGTH,
    Moment,
    UnknownBookError,
    UnknownRenderError,
    regenerate,
    request_render,
    visible_render,
)
from pipeline.styles import UnknownStyleError, visible_style
from pipeline.window import CutoffNotFoundError

router = APIRouter(prefix="/v1", tags=["renders"])


class RenderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    book_id: str = Field(description="The book, e.g. bk_7f3k9q2m4x")
    seq: int = Field(ge=1, description="The reader's position: a paragraph's place in the book")
    style_id: str = Field(description="A preset, e.g. st_anime, or one of the reader's own")
    tweak: str | None = Field(
        default=None,
        max_length=MAX_TWEAK_LENGTH,
        description="A one-off instruction for this image, e.g. 'make it night'",
    )


class RenderOut(BaseModel):
    render_id: str
    book_id: str
    seq: int
    style_id: str
    tweak: str | None = Field(description="As used: lowercased, whitespace collapsed")
    variant: int = Field(description="0 for the first image; Regenerate adds 1, 2, …")
    status: RenderStatus
    image_url: str | None = Field(description="Set once status is done")


def image_url(render: Render, settings: Settings) -> str | None:
    """Where the image is; none until it's drawn."""
    if render.image_key is None:
        return None
    return f"{settings.image_base_url.rstrip('/')}/{render.image_key}"


def _out(render: Render, settings: Settings) -> RenderOut:
    return RenderOut(
        render_id=render.id,
        book_id=render.book_id,
        seq=render.cutoff_seq,
        style_id=render.style_id,
        tweak=render.tweak,
        variant=render.variant,
        status=render.status,
        image_url=image_url(render, settings),
    )


def _respond(render: Render, settings: Settings, response: Response) -> RenderOut:
    # 200 when the image is ready (a cache hit), 202 while it's queued or being drawn.
    if render.status is RenderStatus.DONE:
        response.status_code = status.HTTP_200_OK
    return _out(render, settings)


@router.post(
    "/renders",
    status_code=status.HTTP_202_ACCEPTED,
    responses={status.HTTP_200_OK: {"model": RenderOut}, **NOT_FOUND},
)
async def create_render(  # noqa: PLR0913, PLR0917 - mostly dependencies
    body: RenderRequest,
    session: SessionDep,
    reader: ReaderDep,
    models: ModelsDep,
    settings: SettingsDep,
    response: Response,
) -> RenderOut:
    """Ask for the image of a moment. Returns 200 with the image if this exact render already
    exists, otherwise 202 and a render to poll."""
    moment = Moment(book_id=body.book_id, seq=body.seq, style_id=body.style_id, tweak=body.tweak)
    try:
        await visible_book(session, reader, body.book_id)
        await visible_style(session, reader, body.style_id)
        render = await request_render(session, models, moment)
        await keep_render(session, reader, render)
    except UnknownBookError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "book not found") from None
    except UnknownStyleError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "style not found") from None
    except CutoffNotFoundError:
        error = {
            "type": "value_error",
            "loc": ("body", "seq"),
            "msg": "not a position in this book",
            "input": body.seq,
        }
        raise RequestValidationError([error]) from None
    await notify_when_ready(session, reader, render.id)
    return _respond(render, settings, response)


@router.get("/renders/{render_id}", responses=NOT_FOUND)
async def get_render(
    render_id: str, session: SessionDep, reader: ReaderDep, settings: SettingsDep
) -> RenderOut:
    """A render's status, and its image URL once it's done."""
    try:
        return _out(await visible_render(session, reader, render_id), settings)
    except UnknownRenderError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "render not found") from None


@router.post(
    "/renders/{render_id}/regenerate",
    status_code=status.HTTP_202_ACCEPTED,
    responses={status.HTTP_200_OK: {"model": RenderOut}, **NOT_FOUND},
)
async def regenerate_render(  # noqa: PLR0913, PLR0917 - mostly dependencies
    render_id: str,
    session: SessionDep,
    reader: ReaderDep,
    models: ModelsDep,
    settings: SettingsDep,
    response: Response,
) -> RenderOut:
    """Draw the same moment again with a new seed, as the next variant."""
    try:
        await visible_render(session, reader, render_id)
        render = await regenerate(session, models, render_id)
        await keep_render(session, reader, render)
    except (UnknownRenderError, UnknownBookError, UnknownStyleError):
        # The book or style can only vanish if it was removed after this render was made.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "render not found") from None
    await notify_when_ready(session, reader, render.id)
    return _respond(render, settings, response)
