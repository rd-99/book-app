"""Application factory. Run with ``uvicorn app.main:create_app --factory``."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.routing import APIRoute

import db
from adapters import build_router
from adapters.storage import Bucket, build_storage
from app import routers
from app.settings import Settings, get_settings
from pipeline.matcher import Matcher

API_TITLE = "Book App API"
API_VERSION = "0.1.0"


def operation_id(route: APIRoute) -> str:
    """``get_health`` -> ``getHealth``: stable, readable ids for swift-openapi-generator.

    The operationId is the handler's function name, so renaming a handler is an API change.
    """
    head, *rest = route.name.split("_")
    return head + "".join(part.capitalize() for part in rest)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """One connection pool per process: opened lazily on first use, closed on shutdown."""
    settings: Settings = app.state.settings
    engine = db.create_engine(settings.database_url.get_secret_value())
    app.state.db_engine = engine
    app.state.db_sessions = db.create_session_factory(engine)
    try:
        yield
    finally:
        await engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    logging.basicConfig(level=settings.log_level)

    app = FastAPI(
        title=API_TITLE,
        version=API_VERSION,
        generate_unique_id_function=operation_id,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.models = build_router(settings)
    app.state.images = build_storage(settings, Bucket.IMAGES)
    app.state.epubs = build_storage(settings, Bucket.PRIVATE)
    # One matcher per process: each book's index is loaded on first use and kept (§12).
    app.state.matcher = Matcher(settings.match_thresholds, max_books=settings.match_max_books)
    app.include_router(routers.health.router)
    app.include_router(routers.catalog.router)
    app.include_router(routers.library.router)
    app.include_router(routers.imports.router)
    app.include_router(routers.locate.router)
    app.include_router(routers.renders.router)
    app.include_router(routers.styles.router)
    app.include_router(routers.moments.router)
    app.include_router(routers.reports.router)
    app.include_router(routers.events.router)
    app.include_router(routers.push.router)
    app.include_router(routers.images.router)
    return app
