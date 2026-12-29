"""Things only the app can see (PRODUCT.md §12 "API surface": ``/events``, §13 "Metrics")."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, status
from fastapi.exceptions import HTTPException, RequestValidationError
from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field

from app.dependencies import ReaderDep, SessionDep
from app.routers.errors import NOT_FOUND
from db import EventName
from pipeline.books import UnknownBookError
from pipeline.events import AppEvent, save_event
from pipeline.window import CutoffNotFoundError

router = APIRouter(prefix="/v1", tags=["events"])


MAX_SEQ = 2**31 - 1  # what the column holds


def _in_utc(at: datetime) -> datetime:
    """Refuses the few times that have no UTC date (year 0 or 10000), which can't be stored."""
    try:
        return at.astimezone(UTC)
    except OverflowError:
        msg = "out of range"
        raise ValueError(msg) from None


class EventProps(BaseModel):
    """Which Moment it was. IDs and positions only: never text."""

    model_config = ConfigDict(extra="forbid")

    book_id: str = Field(pattern=r"^bk_[0-9a-z]+$", description="The book, e.g. bk_7f3k9q2m4x")
    seq: int = Field(ge=1, le=MAX_SEQ, strict=True, description="The Moment's position in the book")


class EventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(description="Made by the app when it happens, and kept when sent again")
    name: EventName
    occurred_at: Annotated[AwareDatetime, AfterValidator(_in_utc)] = Field(
        description="When it happened, by the phone's clock, which can be long before it's sent"
    )
    props: EventProps


@router.post("/events", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
async def create_event(body: EventRequest, session: SessionDep, reader: ReaderDep) -> None:
    """Record something the server can't see for itself, such as a Moment opened offline.
    Sending the same event again is fine: it counts once."""
    event = AppEvent(
        id=body.id,
        name=body.name,
        book_id=body.props.book_id,
        seq=body.props.seq,
        occurred_at=body.occurred_at,
    )
    try:
        await save_event(session, reader, event)
    except UnknownBookError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "book not found") from None
    except CutoffNotFoundError:
        error = {
            "type": "value_error",
            "loc": ("body", "props", "seq"),
            "msg": "not a position in this book",
            "input": body.props.seq,
        }
        raise RequestValidationError([error]) from None
