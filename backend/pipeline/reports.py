"""Images a reader says look wrong (PRODUCT.md §12 "API surface": Feedback, §13 "Report reasons").

A report is only stored and counted. Nobody reviews it, and nothing happens to the image.
"""

import logging

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db import Report, ReportReason
from pipeline.render import visible_render

logger = logging.getLogger(__name__)


async def save_report(
    session: AsyncSession, reader: str, render_id: str, reason: ReportReason
) -> None:
    """Store why this image looks wrong to ``reader``. The same report again changes nothing.
    Commits. Raises ``UnknownRenderError`` for a render they can't see."""
    await visible_render(session, reader, render_id)
    await session.execute(
        insert(Report)
        .values(render_id=render_id, user_id=reader, reason=reason)
        .on_conflict_do_nothing()
    )
    await session.commit()
    logger.info("%s reported %s: %s", reader, render_id, reason)
