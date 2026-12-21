"""FastAPI dependencies shared by routers."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from adapters import ModelRouter
from adapters.storage import Storage
from app.settings import Settings
from db import LOCAL_READER_ID
from pipeline.matcher import Matcher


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


def get_epubs(request: Request) -> Storage:
    """The private bucket, where readers' own EPUBs are kept."""
    return request.app.state.epubs


def get_matcher(request: Request) -> Matcher:
    """The process's matcher, holding the books it has matched against in memory."""
    return request.app.state.matcher


def get_reader() -> str:
    """The reader a request acts for. There are no accounts until sign-in comes with OAuth
    (RUT-11's device tokens are skipped), so it's always the one built-in reader."""
    return LOCAL_READER_ID


SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
ModelsDep = Annotated[ModelRouter, Depends(get_models)]
ImagesDep = Annotated[Storage, Depends(get_images)]
EpubsDep = Annotated[Storage, Depends(get_epubs)]
MatcherDep = Annotated[Matcher, Depends(get_matcher)]
ReaderDep = Annotated[str, Depends(get_reader)]
