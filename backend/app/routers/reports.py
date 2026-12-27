"""Reports that an image looks wrong (PRODUCT.md §12 "API surface": ``/reports``)."""

from fastapi import APIRouter, status
from fastapi.exceptions import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.dependencies import ReaderDep, SessionDep
from app.routers.errors import NOT_FOUND
from db import ReportReason
from pipeline.render import UnknownRenderError
from pipeline.reports import save_report

router = APIRouter(prefix="/v1", tags=["reports"])


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    render_id: str = Field(description="The image, e.g. rn_9q2m4x7f3k")
    reason: ReportReason


@router.post("/reports", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
async def create_report(body: ReportRequest, session: SessionDep, reader: ReaderDep) -> None:
    """Say an image looks wrong, and why. Sending the same report again is fine: it counts
    once."""
    try:
        await save_report(session, reader, body.render_id, body.reason)
    except UnknownRenderError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "render not found") from None
