"""Things that happened in the app where the server couldn't see them (PRODUCT.md §12 "API
surface": Events, §13 "Metrics").

The app keeps an event while it has no connection, so it can arrive long after it happened, and
twice if an answer was lost. An event is only stored and counted.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db import Event, EventName, Paragraph
from pipeline.books import visible_book
from pipeline.window import CutoffNotFoundError

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AppEvent:
    id: UUID  # made by the app, and the same each time it sends this event
    name: EventName
    book_id: str
    seq: int
    occurred_at: datetime


async def save_event(session: AsyncSession, reader: str, event: AppEvent) -> None:
    """Store something ``reader`` did. The same event again changes nothing. Commits.

    Raises ``UnknownBookError`` for a book they can't see, and ``CutoffNotFoundError`` for a
    position that isn't in it."""
    await visible_book(session, reader, event.book_id)
    position = await session.scalar(
        select(Paragraph.seq).where(Paragraph.book_id == event.book_id, Paragraph.seq == event.seq)
    )
    if position is None:
        msg = f"{event.book_id} has no paragraph at seq {event.seq}"
        raise CutoffNotFoundError(msg)
    await session.execute(
        insert(Event)
        .values(
            user_id=reader,
            id=event.id,
            name=event.name,
            book_id=event.book_id,
            seq=event.seq,
            occurred_at=event.occurred_at,
        )
        .on_conflict_do_nothing()
    )
    await session.commit()
    logger.info("%s sent %s %s", reader, event.name, event.id)
