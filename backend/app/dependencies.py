"""FastAPI dependencies shared by routers."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """One session per request, closed when the request ends.

    Handlers commit explicitly; anything not committed is rolled back on close.
    """
    async with request.app.state.db_sessions() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
