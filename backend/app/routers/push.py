"""Where to push (PRODUCT.md §12 "API surface": ``/push-tokens``, ``/live-activity-tokens``).

The app sends its tokens here, and the render worker pushes to them (``pipeline.push``). No route
returns a token.
"""

from typing import Annotated

from fastapi import APIRouter, status
from fastapi.exceptions import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.dependencies import ReaderDep, SessionDep
from app.routers.errors import NOT_FOUND
from pipeline import push
from pipeline.render import UnknownRenderError, visible_render

router = APIRouter(prefix="/v1", tags=["push"])

# Apple doesn't promise a token's length, so this only keeps out what can't be one.
Token = Annotated[
    str,
    Field(
        pattern=r"^([0-9a-f]{2})+$",
        max_length=1024,
        description="The token iOS gave the app, as lowercase hexadecimal",
    ),
]


class PushTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: Token


class LiveActivityTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: Token
    render_id: str = Field(description="The render the Live Activity shows, e.g. rn_9q2m4x7f3k")


@router.post("/push-tokens", status_code=status.HTTP_204_NO_CONTENT)
async def save_push_token(body: PushTokenRequest, session: SessionDep, reader: ReaderDep) -> None:
    """Send the reader's notifications to this phone. Sending the same token again is fine."""
    await push.save_push_token(session, reader, body.token)


@router.post("/live-activity-tokens", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
async def save_live_activity_token(
    body: LiveActivityTokenRequest, session: SessionDep, reader: ReaderDep
) -> None:
    """Update this Live Activity as the render is drawn. Ignored if the render is already over."""
    try:
        await visible_render(session, reader, body.render_id)
        await push.save_live_activity_token(session, body.render_id, body.token)
    except UnknownRenderError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "render not found") from None
