import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import SessionDep
from app.main import create_app
from app.settings import Environment, Settings

pytestmark = pytest.mark.anyio


async def test_pgvector_extension_installed(db_session: AsyncSession) -> None:
    result = await db_session.execute(text("SELECT extname FROM pg_extension"))
    assert "vector" in set(result.scalars())


async def test_migrations_at_head(db_session: AsyncSession) -> None:
    result = await db_session.execute(text("SELECT count(*) FROM alembic_version"))
    assert result.scalar_one() == 1


# Runs twice: the second run only passes if the first run's committed table was rolled back.
@pytest.mark.parametrize("run", [1, 2])
async def test_each_test_is_rolled_back(db_session: AsyncSession, run: int) -> None:
    exists = await db_session.execute(text("SELECT to_regclass('isolation_probe') IS NOT NULL"))
    assert exists.scalar_one() is False, f"run {run} saw a table left by an earlier test"
    await db_session.execute(text("CREATE TABLE isolation_probe (id int)"))
    await db_session.commit()


def test_session_dependency_gives_each_request_a_session(database_url: str) -> None:
    app: FastAPI = create_app(Settings(env=Environment.TEST, database_url=database_url))

    @app.get("/_probe")
    async def probe(session: SessionDep) -> dict[str, int]:
        return {"one": (await session.execute(text("SELECT 1"))).scalar_one()}

    with TestClient(app) as client:
        assert client.get("/_probe").json() == {"one": 1}
