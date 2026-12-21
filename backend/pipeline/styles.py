"""Art styles (PRODUCT.md §9 "Styles"): the built-in presets and each reader's own.

A preset is ours, seen by every reader, with its prompt kept on the server. A custom style is a
description a reader wrote: it is the style's prompt, only they can see or use it, and it works
in any book. A style the reader can't see is answered like one that doesn't exist. The CLI and
the workers act for the server and don't ask.

Presets have preview pictures, shipped with the code in ``style_previews/`` and copied into the
images bucket by ``publish_previews`` (``bookapp styles publish-previews``). To change a picture,
replace its file and publish again: its key has a hash of the picture in it, so caches never show
the old one.
"""

import asyncio
import hashlib
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from adapters.storage import Bucket, Storage
from db import Style
from db.ids import new_id

PREVIEWS_DIR = Path(__file__).parent / "style_previews"  # <style id>.jpg
PREVIEW_PREFIX = "styles/"  # in the images bucket

# The app checks the same limits before sending (Core's ``StyleDraft``).
MAX_NAME_LENGTH = 40
MIN_DESCRIPTION_LENGTH = 10
MAX_DESCRIPTION_LENGTH = 500


class UnknownStyleError(LookupError):
    """No style has this ID, as far as this reader can see."""


def usable_by(reader: str) -> ColumnElement[bool]:
    """The condition on ``Style`` for the styles ``reader`` can see and draw in."""
    return or_(Style.owner_id.is_(None), Style.owner_id == reader)


async def visible_style(session: AsyncSession, reader: str, style_id: str) -> Style:
    """Raises ``UnknownStyleError``."""
    style = await session.scalar(select(Style).where(Style.id == style_id, usable_by(reader)))
    if style is None:
        raise UnknownStyleError(style_id)
    return style


async def list_styles(session: AsyncSession, reader: str) -> Sequence[Style]:
    """The presets in their set order, then the reader's own, oldest first."""
    rows = await session.scalars(
        select(Style)
        .where(usable_by(reader))
        .order_by(Style.sort_order.asc().nulls_last(), Style.created_at, Style.id)
    )
    return rows.all()


async def create_style(session: AsyncSession, reader: str, name: str, description: str) -> Style:
    """A style of the reader's own, to use in any book. Doesn't commit."""
    style = Style(id=new_id("st"), owner_id=reader, name=name, prompt=description, version=1)
    session.add(style)
    await session.flush()
    await session.refresh(style)
    return style


async def publish_previews(session: AsyncSession, images: Storage) -> int:
    """Store the presets' pictures and point the presets at them. Returns how many presets have
    one. Running it again changes nothing. Commits."""
    if images.bucket is not Bucket.IMAGES:
        msg = "style previews go in the images bucket"
        raise ValueError(msg)
    presets = await session.scalars(select(Style).where(Style.owner_id.is_(None)))
    published = 0
    for style in presets:
        picture = PREVIEWS_DIR / f"{style.id}.jpg"
        if not await asyncio.to_thread(picture.is_file):
            continue
        data = await asyncio.to_thread(picture.read_bytes)
        key = f"{PREVIEW_PREFIX}{style.id}-{hashlib.sha256(data).hexdigest()[:16]}.jpg"
        if not await images.exists(key):
            await images.put(key, data, content_type="image/jpeg")
        style.preview_keys = [key]
        published += 1
    await session.commit()  # after the files: a preset never points at a missing picture
    return published
