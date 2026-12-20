"""Telling a reader who left the app how their image is coming along (PRODUCT.md §12 "Real-time
flow on the server", step 4).

The API records where to push and who's waiting. The render worker reports each step here: the
render's Live Activities show it, and once the image is ready its readers get one notification.

The payloads are a contract with the app: ``RenderActivityAttributes.ContentState`` and the link
its notifications open (``DeepLink``). They carry a title, a place label and IDs, never book text.
"""

import asyncio
import logging
import time
from collections.abc import Sequence
from enum import StrEnum
from typing import Any
from urllib.parse import urlencode

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from adapters.push import Push, PushError, PushSender, PushTokenGoneError, PushType
from db import (
    Book,
    LiveActivityToken,
    PushToken,
    Render,
    RenderStatus,
    RenderWaiter,
)
from pipeline.library import place_label
from pipeline.render import UnknownRenderError

logger = logging.getLogger(__name__)

# A slow push must not hold up the drawing it's about.
SEND_TIMEOUT_S = 3.0
# The same as the app's own Live Activity updates: with no news for this long it says so, and once
# it's over it stays on the Lock Screen for an hour.
STALE_AFTER_S = 60
KEPT_ON_LOCK_SCREEN_S = 60 * 60


class RenderStep(StrEnum):
    """What a Live Activity shows. The names are the app's (``RenderActivityAttributes.Step``)."""

    WAITING = "waiting"
    READING = "reading"
    DRAWING = "drawing"
    READY = "ready"
    FAILED = "failed"

    @property
    def is_final(self) -> bool:
        return self in {RenderStep.READY, RenderStep.FAILED}


async def save_push_token(session: AsyncSession, user_id: str, token: str) -> None:
    """Send this reader's notifications to this phone too. A phone has one reader at a time, so
    a token someone else had moves to them. Commits."""
    await session.execute(
        insert(PushToken)
        .values(token=token, user_id=user_id)
        .on_conflict_do_update(index_elements=[PushToken.token], set_={"user_id": user_id})
    )
    await session.commit()


async def save_live_activity_token(session: AsyncSession, render_id: str, token: str) -> None:
    """Send this render's steps to this Live Activity. Does nothing when the render is over: the
    app was running to send this, so it sees the end for itself. Commits.

    Raises ``UnknownRenderError``."""
    if await _is_going(session, render_id):
        await session.execute(
            insert(LiveActivityToken)
            .values(token=token, render_id=render_id)
            .on_conflict_do_update(
                index_elements=[LiveActivityToken.token], set_={"render_id": render_id}
            )
        )
    await session.commit()


async def notify_when_ready(session: AsyncSession, user_id: str, render_id: str) -> None:
    """Tell this reader when the render is ready, unless it already is. Commits."""
    if await _is_going(session, render_id):
        await session.execute(
            insert(RenderWaiter)
            .values(render_id=render_id, user_id=user_id)
            .on_conflict_do_nothing()
        )
    await session.commit()


async def _is_going(session: AsyncSession, render_id: str) -> bool:
    """Locks the render until the caller commits, so it can't end in between and leave behind a
    row that nothing would ever act on."""
    status = await session.scalar(
        select(Render.status).where(Render.id == render_id).with_for_update(read=True)
    )
    if status is None:
        raise UnknownRenderError(render_id)
    return status in {RenderStatus.QUEUED, RenderStatus.RUNNING}


class RenderPushes:
    """Sends a render's steps to the phones that follow it."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession], sender: PushSender) -> None:
        self._sessions = sessions
        self._sender = sender

    async def send(self, render_id: str, step: RenderStep) -> None:
        """Call it once the step is committed. Pushes are a courtesy: one that can't be sent is
        logged, and never fails the render."""
        try:
            async with self._sessions() as session:
                pushes = await _pushes(session, render_id, step)
                # What's over is forgotten before it's sent, so nobody is ever told twice.
                await session.commit()
            results = await asyncio.gather(*(self._deliver(push) for push in pushes))
            gone = [push.token for push, works in zip(pushes, results, strict=True) if not works]
            if gone:
                async with self._sessions() as session:
                    await _forget(session, gone)
        except Exception:
            logger.exception("Couldn't push step %s of render %s", step, render_id)

    async def _deliver(self, push: Push) -> bool:
        """Returns False if the token will never work again."""
        try:
            async with asyncio.timeout(SEND_TIMEOUT_S):
                await self._sender.send(push)
        except PushTokenGoneError:
            return False
        except (PushError, TimeoutError) as error:
            logger.warning("A %s push wasn't delivered: %r", push.type, error)
        return True


async def _pushes(session: AsyncSession, render_id: str, step: RenderStep) -> list[Push]:
    """Everything to send for this step. Takes back the render's rows when the step is final."""
    activities = LiveActivityToken.render_id == render_id
    if not step.is_final:
        tokens = await session.scalars(select(LiveActivityToken.token).where(activities))
        return _live_activity_pushes(tokens.all(), step)

    tokens = await session.scalars(
        delete(LiveActivityToken).where(activities).returning(LiveActivityToken.token)
    )
    pushes = _live_activity_pushes(tokens.all(), step)
    waiting = await session.scalars(
        delete(RenderWaiter)
        .where(RenderWaiter.render_id == render_id)
        .returning(RenderWaiter.user_id)
    )
    readers = waiting.all()
    if step is RenderStep.READY and readers:
        phones = await session.scalars(
            select(PushToken.token).where(PushToken.user_id.in_(readers))
        )
        pushes += await _ready_pushes(session, phones.all(), render_id)
    return pushes


def _live_activity_pushes(tokens: Sequence[str], step: RenderStep) -> list[Push]:
    now = int(time.time())
    aps: dict[str, Any] = {"timestamp": now, "content-state": {"step": step}}
    if step.is_final:
        aps |= {"event": "end", "dismissal-date": now + KEPT_ON_LOCK_SCREEN_S}
    else:
        aps |= {"event": "update", "stale-date": now + STALE_AFTER_S}
    return [Push(PushType.LIVE_ACTIVITY, token, {"aps": aps}) for token in tokens]


async def _ready_pushes(session: AsyncSession, tokens: Sequence[str], render_id: str) -> list[Push]:
    """The same notification the app shows while iOS still lets it run. It uses the render's ID
    too, so one replaces the other."""
    render = await session.get_one(Render, render_id)
    book = await session.get_one(Book, render.book_id)
    label = await place_label(session, book, render.cutoff_seq)
    query = urlencode({"book": book.id, "seq": render.cutoff_seq, "render": render.id})
    payload = {
        "aps": {
            "alert": {"title": "Your image is ready", "body": f"{book.title}\n{label}"},
            "sound": "default",
        },
        "link": f"bookapp://moment?{query}",
    }
    return [Push(PushType.ALERT, token, payload, collapse_id=render.id) for token in tokens]


async def _forget(session: AsyncSession, tokens: Sequence[str]) -> None:
    await session.execute(delete(PushToken).where(PushToken.token.in_(tokens)))
    await session.execute(delete(LiveActivityToken).where(LiveActivityToken.token.in_(tokens)))
    await session.commit()
