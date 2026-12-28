"""A reader's Moments: the places in a book they have images of (PRODUCT.md §11 "Screens":
Moments, §10 "Variants").

The API records who asked for each render (``keep_render``). Only finished images are ever
listed, so a Moment appears with its first one, and a failed render never shows up.

An image stands for its Moment in lists: the one the reader chose, and until then the first they
had, which is also what the app shows. Nothing here is book text (§12 licensing boundary).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from itertools import groupby

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db import Book, Moment, MomentRender, Render, RenderStatus
from db.ids import new_id
from pipeline.books import UnknownBookError, visible_book
from pipeline.library import places
from pipeline.locate import Place


class UnknownMomentError(LookupError):
    """This reader has no Moment with this ID, or it has no finished image yet."""


class NotInMomentError(ValueError):
    """The render isn't one of the Moment's finished images."""


@dataclass(frozen=True, slots=True)
class MomentImage:
    render: Render
    drawn_at: datetime  # when the reader first had it: later than drawn, if it was a cache hit


@dataclass(frozen=True, slots=True)
class ReaderMoment:
    moment: Moment
    place: Place
    images: tuple[MomentImage, ...]  # oldest first, never empty

    @property
    def shown_render_id(self) -> str:
        """The image that stands for it."""
        return self.moment.shown_render_id or self.images[0].render.id


async def keep_render(session: AsyncSession, reader: str, render: Render) -> None:
    """Make ``render`` part of ``reader``'s Moment at its place. Asking for the same one again
    changes nothing. Commits. Raises ``UnknownBookError`` if the book is gone."""
    # Holds the book until the commit: a render only disappears with its book.
    book_id = await session.scalar(
        select(Book.id).where(Book.id == render.book_id).with_for_update(read=True, key_share=True)
    )
    if book_id is None:
        raise UnknownBookError(render.book_id)
    place = {"user_id": reader, "book_id": render.book_id, "seq": render.cutoff_seq}
    await session.execute(
        insert(Moment)
        .values(id=new_id("mo"), **place)
        .on_conflict_do_nothing(index_elements=[Moment.user_id, Moment.book_id, Moment.seq])
    )
    moment_id = await session.scalar(select(Moment.id).filter_by(**place))
    await session.execute(
        insert(MomentRender)
        .values(moment_id=moment_id, render_id=render.id)
        .on_conflict_do_nothing()
    )
    await session.commit()


async def moments(session: AsyncSession, reader: str, book_id: str) -> list[ReaderMoment]:
    """``reader``'s Moments of a book, in the order of the story. Raises ``UnknownBookError``."""
    book = await visible_book(session, reader, book_id)
    rows = await session.scalars(
        select(Moment).where(Moment.user_id == reader, Moment.book_id == book_id)
    )
    return await _with_images(session, book, list(rows))


async def update_moment(
    session: AsyncSession,
    reader: str,
    moment_id: str,
    *,
    favorite: bool | None = None,
    shown_render_id: str | None = None,
) -> ReaderMoment:
    """Change what's given and leave the rest. Raises ``UnknownMomentError`` or
    ``NotInMomentError``. Doesn't commit."""
    row = await session.scalar(
        select(Moment).where(Moment.id == moment_id, Moment.user_id == reader).with_for_update()
    )
    if row is None:
        raise UnknownMomentError(moment_id)
    found = await _with_images(session, await session.get_one(Book, row.book_id), [row])
    if not found:
        raise UnknownMomentError(moment_id)
    [moment] = found
    if shown_render_id is not None:
        if shown_render_id not in {image.render.id for image in moment.images}:
            raise NotInMomentError(shown_render_id)
        row.shown_render_id = shown_render_id
    if favorite is not None:
        row.favorite = favorite
    await session.flush()
    return moment


async def _with_images(
    session: AsyncSession, book: Book, rows: Sequence[Moment]
) -> list[ReaderMoment]:
    """The Moments in ``rows`` that have a finished image, by position. All are of ``book``."""
    by_id = {row.id: row for row in rows}
    drawn_at = func.greatest(MomentRender.requested_at, Render.finished_at)
    images = await session.execute(
        select(MomentRender.moment_id, Render, drawn_at)
        .join(Render, Render.id == MomentRender.render_id)
        .join(Moment, Moment.id == MomentRender.moment_id)
        .where(Moment.id.in_(by_id), Render.status == RenderStatus.DONE)
        .order_by(Moment.seq, drawn_at, Render.id)
    )
    drawn = {
        moment_id: tuple(MomentImage(render, at) for _, render, at in group)
        for moment_id, group in groupby(images, key=lambda image: image[0])
    }
    where = await places(session, book, [by_id[moment_id].seq for moment_id in drawn])
    return [
        ReaderMoment(by_id[moment_id], place, group)
        for (moment_id, group), place in zip(drawn.items(), where, strict=True)
    ]
