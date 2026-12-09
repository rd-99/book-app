"""The render worker (PRODUCT.md §12 "Real-time flow on the server", step 3).

Claims the oldest queued render with ``FOR UPDATE SKIP LOCKED``, so any number of workers can
run side by side without taking the same job, then runs it (``pipeline.render.run_render``).

- A render left ``running`` longer than ``STALE_AFTER`` (its worker died) is claimed again.
- After ``MAX_ATTEMPTS`` claims it's marked failed, so one bad job can't loop forever.
- A rate limit puts the render back in the queue and pauses this worker (§10 "Failure handling").

The worker checks for new jobs every ``POLL_INTERVAL_S``. ``LISTEN/NOTIFY`` comes with SSE steps.
"""

import asyncio
import contextlib
import logging
import signal
from collections.abc import Awaitable, Callable
from datetime import timedelta

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import db
from adapters import AllProvidersFailedError, ModelRouter, RateLimitedError, build_router
from adapters.storage import Bucket, Storage, build_storage
from app.settings import Settings
from db import Render, RenderStatus
from pipeline.render import run_render
from pipeline.window import CutoffNotFoundError

logger = logging.getLogger(__name__)

POLL_INTERVAL_S = 0.5
STALE_AFTER = timedelta(minutes=5)
MAX_ATTEMPTS = 3
DEFAULT_RATE_LIMIT_PAUSE_S = 5.0
MAX_RATE_LIMIT_PAUSE_S = 60.0


async def claim(session: AsyncSession) -> Render | None:
    """Mark the oldest claimable render running and return it, or None if there's none."""
    claimable = (
        select(Render.id)
        .where(
            or_(
                Render.status == RenderStatus.QUEUED,
                and_(
                    Render.status == RenderStatus.RUNNING,
                    Render.claimed_at < func.now() - STALE_AFTER,
                ),
            )
        )
        .order_by(Render.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    claimed = await session.scalars(
        update(Render)
        .where(Render.id == claimable)
        .values(status=RenderStatus.RUNNING, claimed_at=func.now(), attempts=Render.attempts + 1)
        .returning(Render),
        execution_options={"populate_existing": True},
    )
    render = claimed.one_or_none()
    await session.commit()
    return render


async def _set(session: AsyncSession, render_id: str, **values: object) -> None:
    """Update one render from a clean transaction, whatever state the last one ended in."""
    await session.rollback()
    await session.execute(update(Render).where(Render.id == render_id).values(**values))
    await session.commit()


async def _fail(session: AsyncSession, render_id: str, reason: str) -> None:
    await _set(
        session,
        render_id,
        status=RenderStatus.FAILED,
        error=reason,
        finished_at=func.now(),
    )


async def process_one(
    sessions: async_sessionmaker[AsyncSession],
    router: ModelRouter,
    images: Storage,
    *,
    pause: Callable[[float], Awaitable[object]] = asyncio.sleep,
) -> bool:
    """Claim and run one render. Returns False when the queue is empty."""
    async with sessions() as session:
        render = await claim(session)
        if render is None:
            return False
        render_id = render.id
        if render.attempts > MAX_ATTEMPTS:
            logger.warning("Render %s failed: gave up after %d attempts", render_id, MAX_ATTEMPTS)
            await _fail(session, render_id, f"gave up after {MAX_ATTEMPTS} attempts")
            return True

        try:
            await run_render(session, router, images, render)
            await session.commit()
        except RateLimitedError as error:
            wait = min(error.retry_after_s or DEFAULT_RATE_LIMIT_PAUSE_S, MAX_RATE_LIMIT_PAUSE_S)
            logger.warning("Render %s rate limited; back in the queue in %.0f s", render_id, wait)
            # A rate limit isn't the job's fault, so it doesn't count as an attempt.
            await _set(
                session,
                render_id,
                status=RenderStatus.QUEUED,
                claimed_at=None,
                attempts=Render.attempts - 1,
            )
            await pause(wait)
        except (AllProvidersFailedError, CutoffNotFoundError) as error:
            logger.warning("Render %s failed: %s", render_id, error)
            await _fail(session, render_id, str(error))
        except Exception as error:
            logger.exception("Render %s failed unexpectedly", render_id)
            await _fail(session, render_id, f"internal error: {type(error).__name__}")
        else:
            logger.info("Render %s done", render_id)
        return True


async def run(settings: Settings) -> None:
    """Process renders until SIGTERM or SIGINT. A job in progress finishes first."""
    engine = db.create_engine(settings.database_url.get_secret_value())
    sessions = db.create_session_factory(engine)
    router = build_router(settings)
    images = build_storage(settings, Bucket.IMAGES)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError):  # not on every platform
            loop.add_signal_handler(signum, stop.set)

    logger.info("Render worker started")
    try:
        while not stop.is_set():
            if not await process_one(sessions, router, images):
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), POLL_INTERVAL_S)
    finally:
        await engine.dispose()
        logger.info("Render worker stopped")
