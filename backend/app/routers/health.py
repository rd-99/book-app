"""Liveness check used by Compose, the uptime monitor and (later) Cloud Run."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter(tags=["ops"])


class Health(BaseModel):
    status: Literal["ok"]


@router.get("/healthz")
async def get_health() -> Health:
    """Report that the API process is up."""
    return Health(status="ok")
