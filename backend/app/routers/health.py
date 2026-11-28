"""Ops probes, unversioned (CLAUDE.md "Product routes go under /v1; /healthz stays unversioned").

- ``/healthz`` is liveness: the process is up and serving. It never touches dependencies, so a
  database outage doesn't make Docker or Cloud Run restart healthy API containers.
- ``/readyz`` is readiness: the API can do real work, which today means Postgres answers.
  It returns 503 when it can't, so load balancers and the uptime check (PRODUCT.md §12) see it.
"""

import logging
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

import db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["ops"])


class Health(BaseModel):
    status: Literal["ok"]


class Readiness(BaseModel):
    status: Literal["ok", "unavailable"]
    database: Literal["ok", "unreachable"]


@router.get("/healthz")
async def get_health() -> Health:
    """Report that the API process is up (liveness probe)."""
    return Health(status="ok")


@router.get(
    "/readyz",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": Readiness}},
)
async def get_readiness(request: Request, response: Response) -> Readiness:
    """Report whether the API can serve requests: 200 when Postgres answers, 503 when not."""
    try:
        await db.ping(request.app.state.db_engine)
    except (OSError, TimeoutError, SQLAlchemyError) as error:
        # The reason goes to logs only; the response never carries connection details.
        logger.warning("Readiness check failed: database unreachable (%s)", type(error).__name__)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Readiness(status="unavailable", database="unreachable")
    return Readiness(status="ok", database="ok")
