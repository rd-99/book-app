"""Application factory. Run with ``uvicorn app.main:create_app --factory``."""

import logging

from fastapi import FastAPI
from fastapi.routing import APIRoute

from app import routers
from app.settings import Settings, get_settings

API_TITLE = "Book App API"
API_VERSION = "0.1.0"


def operation_id(route: APIRoute) -> str:
    """``get_health`` -> ``getHealth``: stable, readable ids for swift-openapi-generator.

    The operationId is the handler's function name, so renaming a handler is an API change.
    """
    head, *rest = route.name.split("_")
    return head + "".join(part.capitalize() for part in rest)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level)

    app = FastAPI(title=API_TITLE, version=API_VERSION, generate_unique_id_function=operation_id)
    app.state.settings = settings
    app.include_router(routers.health.router)
    return app
