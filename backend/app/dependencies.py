"""FastAPI dependencies shared by routers."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from adapters import ModelRouter
from adapters.storage import Storage
from app.settings import Settings


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """One session per request, closed when the request ends.

    Handlers commit explicitly; anything not committed is rolled back on close.
    """
    async with request.app.state.db_sessions() as session:
        yield session


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_models(request: Request) -> ModelRouter:
    """The model router. The API only reads its model IDs (for render keys); workers call it."""
    return request.app.state.models


def get_images(request: Request) -> Storage:
    return request.app.state.images


SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
ModelsDep = Annotated[ModelRouter, Depends(get_models)]
ImagesDep = Annotated[Storage, Depends(get_images)]
