"""Async engine and session factory (SQLAlchemy 2 + asyncpg)."""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine as _create_async_engine

CONNECT_TIMEOUT_SECONDS = 5
PING_TIMEOUT_SECONDS = 2


def create_engine(url: str) -> AsyncEngine:
    """An engine for ``url`` (``postgresql+asyncpg://...``). It connects lazily, on first use."""
    return _create_async_engine(
        url,
        pool_pre_ping=True,
        connect_args={"timeout": CONNECT_TIMEOUT_SECONDS},
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: objects stay readable after commit without an implicit reload,
    # which async sessions can't do lazily.
    return async_sessionmaker(engine, expire_on_commit=False)


async def ping(engine: AsyncEngine) -> None:
    """Run ``SELECT 1``. Raises if the database doesn't answer within ``PING_TIMEOUT_SECONDS``."""
    async with asyncio.timeout(PING_TIMEOUT_SECONDS), engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
