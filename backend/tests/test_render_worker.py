"""The render worker (PRODUCT.md §12 "Job queue"). Claims commit, so these tests use committed
data on the test database and delete their books afterwards (renders cascade)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

import db
from adapters import Outcome, ProviderError, RateLimitedError
from adapters.storage import Bucket, LocalStorage
from db import ModelCall, Render, RenderStatus, Step
from pipeline.render import Moment, request_render
from tests.render_helpers import STYLE_ID, RefusingImageModel, add_book, delete_books, router_for
from workers.render_worker import MAX_ATTEMPTS, STALE_AFTER, claim, process_one

pytestmark = pytest.mark.anyio


@pytest.fixture
async def sessions(db_engine: AsyncEngine) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    factory = db.create_session_factory(db_engine)
    yield factory
    async with factory() as session:
        ids = await session.scalars(select(db.Book.id).where(db.Book.title == "A Test Book"))
        book_ids = list(ids)
    await delete_books(db_engine, book_ids)


@pytest.fixture
def images(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path, Bucket.IMAGES)


async def queue(
    sessions: async_sessionmaker[AsyncSession], tmp_path: Path, tag: str, seqs: list[int]
) -> list[str]:
    async with sessions() as session:
        book_id = await add_book(session, LocalStorage(tmp_path, Bucket.PRIVATE), tag)
        renders = [
            await request_render(session, router_for(), Moment(book_id, seq, STYLE_ID))
            for seq in seqs
        ]
    return [render.id for render in renders]


async def status_of(sessions: async_sessionmaker[AsyncSession], render_id: str) -> Render:
    async with sessions() as session:
        render = await session.get(Render, render_id)
        assert render is not None
        return render


async def calls_of(
    sessions: async_sessionmaker[AsyncSession], render_id: str
) -> list[tuple[Step, Outcome]]:
    async with sessions() as session:
        calls = await session.scalars(
            select(ModelCall).where(ModelCall.render_id == render_id).order_by(ModelCall.id)
        )
        return [(call.step, call.outcome) for call in calls]


async def test_an_empty_queue_has_nothing_to_claim(
    sessions: async_sessionmaker[AsyncSession], images: LocalStorage
) -> None:
    assert await process_one(sessions, router_for(), images) is False


async def test_the_worker_draws_a_queued_render(
    sessions: async_sessionmaker[AsyncSession], images: LocalStorage, tmp_path: Path
) -> None:
    [render_id] = await queue(sessions, tmp_path, "draw", [5])
    assert await process_one(sessions, router_for(), images) is True
    render = await status_of(sessions, render_id)
    assert render.status is RenderStatus.DONE
    assert render.image_key is not None
    assert await images.exists(render.image_key)
    assert render.attempts == 1
    assert await calls_of(sessions, render_id) == [
        (Step.PROMPT_WRITER, Outcome.OK),
        (Step.IMAGE, Outcome.OK),
    ]


async def test_claiming_by_id_takes_only_that_render(
    sessions: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    older, newer = await queue(sessions, tmp_path, "byid", [1, 2])
    async with sessions() as session:
        claimed = await claim(session, newer)
        assert claimed is not None
        assert claimed.id == newer
        assert await claim(session, newer) is None  # already running
    assert (await status_of(sessions, older)).status is RenderStatus.QUEUED


async def test_the_oldest_render_goes_first(
    sessions: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    first, second = await queue(sessions, tmp_path, "order", [3, 4])
    async with sessions() as session:
        claimed = await claim(session)
        assert claimed is not None
        assert claimed.id == first
        assert claimed.status is RenderStatus.RUNNING
    async with sessions() as session:
        claimed = await claim(session)
        assert claimed is not None
        assert claimed.id == second


async def test_workers_never_claim_the_same_render(
    sessions: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    render_ids = await queue(sessions, tmp_path, "race", [1, 2, 3, 4, 5])

    async def one_claim() -> str | None:
        async with sessions() as session:
            render = await claim(session)
            return None if render is None else render.id

    claimed = await asyncio.gather(*(one_claim() for _ in range(8)))
    taken = [render_id for render_id in claimed if render_id is not None]
    assert sorted(taken) == sorted(render_ids)  # each one exactly once


async def test_a_stale_running_render_is_claimed_again(
    sessions: async_sessionmaker[AsyncSession], tmp_path: Path
) -> None:
    fresh, stale = await queue(sessions, tmp_path, "stale", [1, 2])
    async with sessions() as session:
        await session.execute(
            update(Render)
            .where(Render.id == fresh)
            .values(status=RenderStatus.RUNNING, claimed_at=func.now())
        )
        await session.execute(
            update(Render)
            .where(Render.id == stale)
            .values(
                status=RenderStatus.RUNNING,
                claimed_at=func.now() - STALE_AFTER - timedelta(seconds=1),
            )
        )
        await session.commit()
        claimed = await claim(session)
        assert claimed is not None
        assert claimed.id == stale
        assert await claim(session) is None  # the fresh one is still someone else's


async def test_a_render_that_keeps_dying_is_failed(
    sessions: async_sessionmaker[AsyncSession], images: LocalStorage, tmp_path: Path
) -> None:
    [render_id] = await queue(sessions, tmp_path, "dying", [1])
    async with sessions() as session:
        await session.execute(
            update(Render).where(Render.id == render_id).values(attempts=MAX_ATTEMPTS)
        )
        await session.commit()
    assert await process_one(sessions, router_for(), images) is True
    render = await status_of(sessions, render_id)
    assert render.status is RenderStatus.FAILED
    assert render.error == f"gave up after {MAX_ATTEMPTS} attempts"


async def test_when_every_provider_fails_the_render_fails(
    sessions: async_sessionmaker[AsyncSession], images: LocalStorage, tmp_path: Path
) -> None:
    [render_id] = await queue(sessions, tmp_path, "fails", [1])
    broken = RefusingImageModel(error=ProviderError("HTTP 500"))
    assert await process_one(sessions, router_for(broken), images) is True
    render = await status_of(sessions, render_id)
    assert render.status is RenderStatus.FAILED
    assert render.error is not None
    assert "All providers failed" in render.error
    assert render.image_key is None
    # The failed call is still a cost record (§10 "Cost").
    assert await calls_of(sessions, render_id) == [
        (Step.PROMPT_WRITER, Outcome.OK),
        (Step.IMAGE, Outcome.ERROR),
    ]


async def test_a_rate_limit_puts_the_render_back_and_pauses(
    sessions: async_sessionmaker[AsyncSession], images: LocalStorage, tmp_path: Path
) -> None:
    [render_id] = await queue(sessions, tmp_path, "limited", [1])
    limited = RefusingImageModel(error=RateLimitedError("slow down", retry_after_s=7))
    pauses: list[float] = []

    async def pause(seconds: float) -> None:
        pauses.append(seconds)

    assert await process_one(sessions, router_for(limited), images, pause=pause) is True
    render = await status_of(sessions, render_id)
    assert render.status is RenderStatus.QUEUED
    assert render.claimed_at is None
    assert render.attempts == 0  # not the job's fault
    assert pauses == [7]
    assert await calls_of(sessions, render_id) == [
        (Step.PROMPT_WRITER, Outcome.OK),
        (Step.IMAGE, Outcome.RATE_LIMITED),
    ]


async def test_an_unexpected_error_fails_the_render_without_details(
    sessions: async_sessionmaker[AsyncSession], images: LocalStorage, tmp_path: Path
) -> None:
    [render_id] = await queue(sessions, tmp_path, "bug", [1])
    buggy = RefusingImageModel(error=ZeroDivisionError("oops"))
    assert await process_one(sessions, router_for(buggy), images) is True
    render = await status_of(sessions, render_id)
    assert render.status is RenderStatus.FAILED
    assert render.error == "internal error: ZeroDivisionError"
    assert await calls_of(sessions, render_id) == [(Step.PROMPT_WRITER, Outcome.OK)]
