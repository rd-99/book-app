"""Rendering one moment (PRODUCT.md §10 "The real-time path").

Requesting a render (the API) computes its ``render_key`` and either finds the render already
there (a cache hit, or the same render still in the queue) or queues a new one. Running a render
(the worker) goes text window → prompt writer → image model → images bucket.

No accounts yet (RUT-11 is deferred), so any position in the book is accepted. Spoiler safety
doesn't depend on that: the text window never reads past the requested position (§8).
"""

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from adapters import ImageRequest, ImageResult, LLMRole, ModelRef, ModelRouter, RefusalError
from adapters.storage import Storage
from adapters.types import total_usage
from db import Book, BookStatus, Paragraph, Render, RenderStatus, Style
from db.ids import new_id
from pipeline.prompt_writer import PROMPT_ID, PROMPT_VERSION, ScenePrompt, write_prompt
from pipeline.window import WINDOW_VERSION, CutoffNotFoundError, TextWindow, load_window

logger = logging.getLogger(__name__)

MAX_TWEAK_LENGTH = 200
_EXTENSIONS = {"image/png": "png", "image/webp": "webp", "image/jpeg": "jpg"}


class UnknownBookError(LookupError):
    """No ready book has this ID."""


class UnknownStyleError(LookupError):
    """No style has this ID."""


class UnknownRenderError(LookupError):
    """No render has this ID."""


def normalize_tweak(tweak: str | None) -> str | None:
    """Lowercase, trimmed, whitespace collapsed (§10 "Caching"). Blank means no tweak."""
    if tweak is None:
        return None
    return " ".join(tweak.lower().split()) or None


@dataclass(frozen=True, slots=True)
class Moment:
    """What a reader asks to see: a position in a book, in a style, maybe with a tweak."""

    book_id: str
    seq: int
    style_id: str
    tweak: str | None = None
    variant: int = 0


@dataclass(frozen=True, slots=True)
class RenderInputs:
    """Everything that decides what a render looks like (PRODUCT.md §10 "Caching")."""

    book_id: str
    source_sha256: str
    cutoff_seq: int
    style_id: str
    style_version: int
    tweak: str | None  # normalized
    prompt_model: ModelRef
    image_model: ModelRef
    variant: int

    @property
    def key(self) -> str:
        """The render key: equal inputs give an equal key, and any change gives a new one."""
        payload = {
            "book": f"{self.book_id}@{self.source_sha256}",
            "cutoff": self.cutoff_seq,
            "window": WINDOW_VERSION,
            "style": f"{self.style_id}@{self.style_version}",
            "tweak": self.tweak or "",
            "pipe": f"{PROMPT_ID}@v{PROMPT_VERSION}+{self.prompt_model}+{self.image_model}",
            "variant": self.variant,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode()).hexdigest()


def image_key(key: str, media_type: str) -> str:
    """Where the image lives in the images bucket: unguessable, one file per render key."""
    try:
        extension = _EXTENSIONS[media_type]
    except KeyError:
        msg = f"unsupported image type {media_type!r}"
        raise ValueError(msg) from None
    return f"renders/{key}.{extension}"


def seed_for(key: str) -> int:
    """A stable seed per render key, so each variant gets its own (§10 "Variants")."""
    return int(key[:8], 16)


async def request_render(session: AsyncSession, router: ModelRouter, moment: Moment) -> Render:
    """The render for ``moment``: the existing one if its key is already known, otherwise a
    new queued one. A failed render is queued again. Commits."""
    book = await session.get(Book, moment.book_id)
    if book is None or book.status is not BookStatus.READY:
        raise UnknownBookError(moment.book_id)
    style = await session.get(Style, moment.style_id)
    if style is None:
        raise UnknownStyleError(moment.style_id)
    found = await session.scalar(
        select(Paragraph.seq).where(
            Paragraph.book_id == moment.book_id, Paragraph.seq == moment.seq
        )
    )
    if found is None:
        msg = f"{moment.book_id} has no paragraph at seq {moment.seq}"
        raise CutoffNotFoundError(msg)

    inputs = RenderInputs(
        book_id=book.id,
        source_sha256=book.source_sha256,
        cutoff_seq=moment.seq,
        style_id=style.id,
        style_version=style.version,
        tweak=normalize_tweak(moment.tweak),
        prompt_model=router.llm_model(LLMRole.DIRECTOR),
        image_model=router.image_model,
        variant=moment.variant,
    )
    key = inputs.key
    await session.execute(
        insert(Render)
        .values(
            id=new_id("rn"),
            render_key=key,
            book_id=inputs.book_id,
            cutoff_seq=inputs.cutoff_seq,
            style_id=inputs.style_id,
            style_version=inputs.style_version,
            tweak=inputs.tweak,
            variant=inputs.variant,
            status=RenderStatus.QUEUED,
        )
        .on_conflict_do_nothing(index_elements=[Render.render_key])
    )
    await session.execute(
        update(Render)
        .where(Render.render_key == key, Render.status == RenderStatus.FAILED)
        .values(status=RenderStatus.QUEUED, error=None, attempts=0, claimed_at=None)
    )
    await session.commit()
    render = await session.scalar(
        select(Render).where(Render.render_key == key).execution_options(populate_existing=True)
    )
    if render is None:  # inserted above, or already there
        msg = f"render {key} vanished after insert"
        raise RuntimeError(msg)
    return render


async def regenerate(session: AsyncSession, router: ModelRouter, render_id: str) -> Render:
    """The next variant of the same moment: same inputs, a new seed (§10 "Variants"). Commits."""
    base = await session.get(Render, render_id)
    if base is None:
        raise UnknownRenderError(render_id)
    highest = await session.scalar(
        select(func.max(Render.variant)).where(
            Render.book_id == base.book_id,
            Render.cutoff_seq == base.cutoff_seq,
            Render.style_id == base.style_id,
            Render.tweak.is_not_distinct_from(base.tweak),
        )
    )
    moment = Moment(
        book_id=base.book_id,
        seq=base.cutoff_seq,
        style_id=base.style_id,
        tweak=base.tweak,
        variant=(highest or 0) + 1,
    )
    return await request_render(session, router, moment)


@dataclass(frozen=True, slots=True)
class Drawing:
    scene: ScenePrompt
    prompt: str  # exactly what the image model was given
    image: ImageResult
    cost_usd: Decimal  # every model call, failed ones included


def image_prompt(scene: ScenePrompt) -> str:
    if not scene.avoid:
        return scene.prompt
    return f"{scene.prompt}\n\nAvoid: {'; '.join(scene.avoid)}."


async def draw(
    router: ModelRouter, window: TextWindow, *, style_prompt: str, tweak: str | None, seed: int
) -> Drawing:
    """Prompt writer, then image model. If the image model refuses, the prompt writer writes
    a more restrained prompt once; if that's refused too, the router falls back (§10)."""
    written = await write_prompt(router, window, style_prompt=style_prompt, tweak=tweak)
    attempts = list(written.attempts)
    prompt = image_prompt(written.result)
    try:
        rendered = await router.render(
            ImageRequest(prompt=prompt, seed=seed), fallback_on_refusal=False
        )
    except RefusalError as refusal:
        logger.info("Image model refused; asking the prompt writer for a restrained prompt")
        attempts += refusal.attempts
        written = await write_prompt(
            router, window, style_prompt=style_prompt, tweak=tweak, restrained=True
        )
        attempts += written.attempts
        prompt = image_prompt(written.result)
        rendered = await router.render(ImageRequest(prompt=prompt, seed=seed))
    attempts += rendered.attempts
    return Drawing(written.result, prompt, rendered.result, total_usage(attempts).cost_usd)


async def run_render(
    session: AsyncSession, router: ModelRouter, images: Storage, render: Render
) -> None:
    """Draw ``render`` and store its image. Sets the row to done; the caller commits.

    Raises the router's errors and ``CutoffNotFoundError`` unchanged.
    """
    style = await session.get(Style, render.style_id)
    if style is None:
        raise UnknownStyleError(render.style_id)
    window = await load_window(session, render.book_id, render.cutoff_seq)
    drawing = await draw(
        router,
        window,
        style_prompt=style.prompt,
        tweak=render.tweak,
        seed=seed_for(render.render_key),
    )
    key = image_key(render.render_key, drawing.image.media_type)
    await images.put(key, drawing.image.image, content_type=drawing.image.media_type)

    render.status = RenderStatus.DONE
    render.image_key = key
    render.drawn_seq = drawing.scene.seq
    render.image_prompt = drawing.prompt
    render.prompt_model = str(drawing.scene.model)
    render.image_model = str(drawing.image.model)
    render.cost_usd = drawing.cost_usd
    render.error = None
    render.finished_at = datetime.now(UTC)
