"""The render worker (PRODUCT.md §12 "Real-time flow on the server", step 3).

Claims the oldest queued render with ``FOR UPDATE SKIP LOCKED``, so any number of workers can
run side by side without taking the same job, then runs it (``pipeline.render.run_render``).

- A render left ``running`` longer than ``STALE_AFTER`` (its worker died) is claimed again.
- After ``MAX_ATTEMPTS`` claims it's marked failed, so one bad job can't loop forever.
- Each step is pushed to the phones that follow the render (``pipeline.push``).
- A render deleted with its book while it's being drawn is dropped, and its image with it.
- A rate limit puts the render back in the queue and pauses this worker (§10 "Failure handling").

The worker checks for new jobs every ``POLL_INTERVAL_S``. ``LISTEN/NOTIFY`` comes with SSE steps.
"""

import asyncio
import contextlib
import logging
import signal
from collections.abc import Awaitable, Callable, Sequence
from datetime import timedelta

import httpx2
from sqlalchemy import and_, func, or_, select, true, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import db
from adapters import AllProvidersFailedError, ModelRouter, RateLimitedError, build_router
from adapters.push import build_push_sender
from adapters.storage import Bucket, Storage, build_storage
from app.settings import Settings
from db import ModelCall, Render, RenderStatus
from pipeline.push import RenderPushes, RenderStep
from pipeline.render import IMAGE_EXTENSIONS, CallLog, image_key, run_render
from pipeline.window import CutoffNotFoundError

logger = logging.getLogger(__name__)

POLL_INTERVAL_S = 0.5
STALE_AFTER = timedelta(minutes=5)
MAX_ATTEMPTS = 3
DEFAULT_RATE_LIMIT_PAUSE_S = 5.0
MAX_RATE_LIMIT_PAUSE_S = 60.0


async def claim(session: AsyncSession, render_id: str | None = None) -> Render | None:
    """Mark the oldest claimable render running and return it, or None if there's none.
    With ``render_id``, only that render (``bookapp render`` draws one without a worker)."""
    only = Render.id == render_id if render_id is not None else true()
    claimable = (
        select(Render.id)
        .where(
            only,
            or_(
                Render.status == RenderStatus.QUEUED,
                and_(
                    Render.status == RenderStatus.RUNNING,
                    Render.claimed_at < func.now() - STALE_AFTER,
                ),
            ),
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


async def _set(
    session: AsyncSession, render_id: str, calls: Sequence[ModelCall], **values: object
) -> bool:
    """Update one render and add its cost records from a clean transaction, whatever state the
    last one ended in. False if the render is gone: its book was deleted meanwhile, and there's
    nothing left to record against."""
    await session.rollback()
    updated = await session.execute(
        update(Render).where(Render.id == render_id).values(**values).returning(Render.id)
    )
    if updated.first() is None:
        await session.rollback()
        return False
    session.add_all(calls)
    await session.commit()
    return True


async def fail(
    session: AsyncSession, render_id: str, reason: str, log: CallLog | None = None
) -> bool:
    """Mark the render failed, keeping the cost of the calls it made (§10 "Cost"). False if the
    render is gone."""
    calls = log.rows(render_id) if log else []
    return await _set(
        session, render_id, calls, status=RenderStatus.FAILED, error=reason, finished_at=func.now()
    )


async def discard_image(images: Storage, render_key: str) -> None:
    """Remove whatever image was stored for a render that no longer exists."""
    for media_type in IMAGE_EXTENSIONS:
        await images.delete(image_key(render_key, media_type))


async def requeue(session: AsyncSession, render_id: str, log: CallLog | None = None) -> None:
    """Back in the queue after a rate limit, which isn't the job's fault: not an attempt."""
    calls = log.rows(render_id) if log else []
    await _set(
        session,
        render_id,
        calls,
        status=RenderStatus.QUEUED,
        claimed_at=None,
        attempts=Render.attempts - 1,
    )


async def process_one(
    sessions: async_sessionmaker[AsyncSession],
    router: ModelRouter,
    images: Storage,
    *,
    pushes: RenderPushes | None = None,
    pause: Callable[[float], Awaitable[object]] = asyncio.sleep,
) -> bool:
    """Claim and run one render. Returns False when the queue is empty."""

    async def push(step: RenderStep) -> None:
        if pushes is not None:
            await pushes.send(render_id, step)

    async with sessions() as session:
        render = await claim(session)
        if render is None:
            return False
        render_id, render_key = render.id, render.render_key
        if render.attempts > MAX_ATTEMPTS:
            logger.warning("Render %s failed: gave up after %d attempts", render_id, MAX_ATTEMPTS)
            await fail(session, render_id, f"gave up after {MAX_ATTEMPTS} attempts")
            await push(RenderStep.FAILED)
            return True

        log = CallLog()
        try:
            await push(RenderStep.READING)
            await run_render(
                session, router, images, render, log, on_drawing=lambda: push(RenderStep.DRAWING)
            )
            await session.commit()
        except RateLimitedError as error:
            wait = min(error.retry_after_s or DEFAULT_RATE_LIMIT_PAUSE_S, MAX_RATE_LIMIT_PAUSE_S)
            logger.warning("Render %s rate limited; back in the queue in %.0f s", render_id, wait)
            await requeue(session, render_id, log)
            await push(RenderStep.WAITING)
            await pause(wait)
        except (AllProvidersFailedError, CutoffNotFoundError) as error:
            logger.warning("Render %s failed: %s", render_id, error)
            await fail(session, render_id, str(error), log)
            await push(RenderStep.FAILED)
        except Exception as error:
            if await fail(session, render_id, f"internal error: {type(error).__name__}", log):
                logger.exception("Render %s failed unexpectedly", render_id)
                await push(RenderStep.FAILED)
            else:  # nobody is left to tell
                logger.info("Render %s was deleted with its book while being drawn", render_id)
                await discard_image(images, render_key)
        else:
            logger.info("Render %s done", render_id)
            await push(RenderStep.READY)
        return True


async def run(settings: Settings) -> None:
    """Process renders until SIGTERM or SIGINT. A job in progress finishes first."""
    engine = db.create_engine(settings.database_url.get_secret_value())
    sessions = db.create_session_factory(engine)
    http = httpx2.AsyncClient()  # for real model calls; the adapters set per-call timeouts
    router = build_router(settings, http=http)
    images = build_storage(settings, Bucket.IMAGES)
    pushes = RenderPushes(sessions, build_push_sender(settings))

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError):  # not on every platform
            loop.add_signal_handler(signum, stop.set)

    logger.info("Render worker started")
    try:
        while not stop.is_set():
            if not await process_one(sessions, router, images, pushes=pushes):
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(stop.wait(), POLL_INTERVAL_S)
    finally:
        await http.aclose()
        await engine.dispose()
        logger.info("Render worker stopped")
