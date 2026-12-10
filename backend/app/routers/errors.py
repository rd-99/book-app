"""Error bodies shared by the routers."""

from fastapi import status
from pydantic import BaseModel


class ErrorOut(BaseModel):
    detail: str


NOT_FOUND = {status.HTTP_404_NOT_FOUND: {"model": ErrorOut}}
