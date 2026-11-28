"""Test database: one fresh Postgres database per pytest run, one rolled-back transaction per test.

The database lives on a running Postgres server (locally the Compose ``db``; in CI a service
container). Each run drops and recreates it from the migrations, runs the suite, and drops it
again, so it leaves nothing behind. Tests that don't use these fixtures never touch Postgres.

    docker compose up -d db     # from the repo root
    uv run pytest
"""

import asyncio
import ipaddress
import os
import socket
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

import db

DEFAULT_TEST_DATABASE_URL = "postgresql+asyncpg://bookapp:bookapp@localhost:5432/bookapp_test"
TEST_DATABASE_SUFFIX = "_test"
SETTINGS_ENV_PREFIX = "BOOKAPP_"
# Read once at import, before the per-test fixture below clears BOOKAPP_* variables.
TEST_DATABASE_URL = os.environ.get("BOOKAPP_TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL)
BACKEND_DIR = Path(__file__).resolve().parent.parent


class NetworkAccessError(RuntimeError):
    """Raised when a test tries to reach anything but this machine."""


def _is_local(address: object) -> bool:
    if isinstance(address, str | bytes):  # AF_UNIX socket path
        return True
    host = address[0] if isinstance(address, tuple) else address
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(str(host).split("%", 1)[0]).is_loopback
    except ValueError:
        return False  # a hostname other than localhost


@pytest.fixture(autouse=True, scope="session")
def _no_network() -> Iterator[None]:
    """Tests never reach the network: only loopback (the test Postgres) and Unix sockets."""
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def guard(address: object) -> None:
        if not _is_local(address):
            msg = f"Tests must not use the network (tried to connect to {address!r})"
            raise NetworkAccessError(msg)

    def connect(self: socket.socket, address: object) -> None:
        guard(address)
        real_connect(self, address)

    def connect_ex(self: socket.socket, address: object) -> int:
        guard(address)
        return real_connect_ex(self, address)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket.socket, "connect", connect)
        patch.setattr(socket.socket, "connect_ex", connect_ex)
        yield


@pytest.fixture(autouse=True)
def _hermetic_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests see only the settings they pass in, never BOOKAPP_* from the shell or CI."""
    for name in list(os.environ):
        if name.startswith(SETTINGS_ENV_PREFIX):
            monkeypatch.delenv(name)


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    # Session-scoped so the session-scoped async engine below shares one event loop with tests.
    return "asyncio"


def _admin_dsn(url: str) -> tuple[str, str]:
    """Return (dsn for the server's ``postgres`` maintenance database, test database name)."""
    parsed = make_url(url)
    name = parsed.database or ""
    if not name.endswith(TEST_DATABASE_SUFFIX):
        msg = f"Refusing to recreate database {name!r}: test database names must end in '_test'"
        raise pytest.UsageError(msg)
    admin = parsed.set(drivername="postgresql", database="postgres")
    return admin.render_as_string(hide_password=False), name


async def _recreate(admin_dsn: str, name: str, *, create: bool) -> None:
    try:
        connection = await asyncpg.connect(admin_dsn, timeout=5)
    except (OSError, asyncpg.PostgresError) as error:
        msg = (
            f"Can't reach the test Postgres ({type(error).__name__}: {error}). "
            "Start it with `docker compose up -d db`, or set BOOKAPP_TEST_DATABASE_URL."
        )
        raise pytest.UsageError(msg) from error
    try:
        # The name passed the _test check above and comes from our own config, not user input.
        await connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        if create:
            await connection.execute(f'CREATE DATABASE "{name}"')
    finally:
        await connection.close()


def _alembic(url: str) -> Config:
    config = Config(BACKEND_DIR / "alembic.ini")
    config.attributes["database_url"] = url
    config.attributes["configure_logger"] = False  # keep pytest's log capture
    return config


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """URL of a freshly migrated test database. Dropped at the end of the run."""
    url = TEST_DATABASE_URL
    admin_dsn, name = _admin_dsn(url)
    asyncio.run(_recreate(admin_dsn, name, create=True))

    config = _alembic(url)
    # Upgrade, downgrade, upgrade: proves every migration's downgrade works on each run.
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")

    yield url

    asyncio.run(_recreate(admin_dsn, name, create=False))


@pytest.fixture(scope="session")
async def db_engine(database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = db.create_engine(database_url)
    yield engine
    await engine.dispose()


@pytest.fixture
async def db_session(db_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """A session whose work is rolled back after the test, even if the test commits.

    The connection holds an outer transaction; the session runs inside a savepoint, so
    ``session.commit()`` only releases the savepoint and the final rollback undoes everything.
    """
    async with db_engine.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()
