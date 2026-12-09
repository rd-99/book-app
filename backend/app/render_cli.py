"""``bookapp render``: draw one moment now, without a worker, and save the image locally.

    bookapp render <book_id> <seq> --style anime [--tweak "make it night"] [--variant 1]
    BOOKAPP_MODEL_ADAPTERS=real bookapp render ...        # real models (PRODUCT.md §10)
    bookapp render ... --record-fixtures                  # save the prompt writer's answers

It goes through the same steps as the API and the worker: the render is requested (so a
finished one is a cache hit), claimed, drawn and recorded with its cost records. Then it prints
each model call's model, outcome, latency, tokens and cost.

It never prints book text. The image prompt can echo the book, so it's only written next to the
image, in the local output folder (git-ignored under ``.data/``).
"""

import asyncio
from dataclasses import dataclass
from pathlib import Path

import httpx2
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import db
from adapters import AdapterError, LLMRole, ModelRouter, RateLimitedError, build_router
from adapters.fake.recorder import FixtureRecorder
from adapters.storage import Bucket, Storage, build_storage
from app.settings import Settings
from db import Book, ModelCall, Render, RenderStatus
from pipeline.render import (
    CallLog,
    Moment,
    UnknownBookError,
    UnknownStyleError,
    request_render,
    run_render,
)
from pipeline.window import CutoffNotFoundError
from workers.render_worker import claim, fail, requeue

DEFAULT_OUT_DIR = Path(".data/renders")


@dataclass(frozen=True, slots=True)
class RenderArgs:
    book_id: str
    seq: int
    style: str
    tweak: str | None = None
    variant: int = 0
    out_dir: Path = DEFAULT_OUT_DIR
    record_fixtures: bool = False


class RenderCommandError(Exception):
    """Something the user can fix: printed as ``bookapp: <message>``."""


def style_id(style: str) -> str:
    """``anime`` or ``st_anime`` → ``st_anime``; ``oil-painting`` → ``st_oil_painting``."""
    slug = style.strip().lower().replace("-", "_").replace(" ", "_")
    return slug if slug.startswith("st_") else f"st_{slug}"


async def render_command(args: RenderArgs, settings: Settings) -> list[str]:
    """Draw (or find) the render and return the lines to print. Raises ``RenderCommandError``."""
    record_to = None
    if args.record_fixtures:
        if settings.fake_fixtures_dir is None:
            msg = "--record-fixtures needs BOOKAPP_FAKE_FIXTURES_DIR (a git-ignored folder)"
            raise RenderCommandError(msg)
        record_to = settings.fake_fixtures_dir
    engine = db.create_engine(settings.database_url.get_secret_value())
    images = build_storage(settings, Bucket.IMAGES)
    try:
        async with httpx2.AsyncClient() as http, db.create_session_factory(engine)() as session:
            router = build_router(settings, http=http, record_fixtures_to=record_to)
            moment = Moment(args.book_id, args.seq, style_id(args.style), args.tweak, args.variant)
            try:
                render = await request_render(session, router, moment)
            except UnknownBookError:
                msg = f"no ready book {args.book_id}"
                raise RenderCommandError(msg) from None
            except UnknownStyleError:
                msg = f"no style {style_id(args.style)}"
                raise RenderCommandError(msg) from None
            except CutoffNotFoundError:
                msg = f"{args.book_id} has no paragraph at seq {args.seq}"
                raise RenderCommandError(msg) from None
            lines = [await _heading(session, render)]
            if render.status is RenderStatus.DONE:
                lines.append(f"  already drawn: render {render.id} came from the cache, $0")
            else:
                await _draw(session, router, images, render)
                lines += _call_lines(await _calls(session, render.id))
            lines += await _save(images, render, args.out_dir)
            director = router.batch_llm(LLMRole.DIRECTOR)  # the primary prompt-writer LLM
            if isinstance(director, FixtureRecorder):
                count = len(director.recorded)
                lines.append(f"  fixtures      {count} recorded under {record_to}")
            return lines
    finally:
        await engine.dispose()


async def _heading(session: AsyncSession, render: Render) -> str:
    title = await session.scalar(select(Book.title).where(Book.id == render.book_id))
    tweak = f" · tweak {render.tweak!r}" if render.tweak else ""
    return (
        f"{title} · seq {render.cutoff_seq} · {render.style_id}{tweak} · "
        f"variant {render.variant} · {render.id}"
    )


async def _draw(
    session: AsyncSession, router: ModelRouter, images: Storage, render: Render
) -> None:
    """Claim the render so no worker takes it too, draw it and commit."""
    render_id = render.id
    claimed = await claim(session, render_id)
    if claimed is None:
        msg = f"a worker is drawing {render_id} right now; run the command again in a moment"
        raise RenderCommandError(msg)
    log = CallLog()
    try:
        await run_render(session, router, images, claimed, log)
        await session.commit()
    except RateLimitedError as error:
        await requeue(session, render_id, log)
        msg = f"rate limited ({error}); {render_id} is back in the queue"
        raise RenderCommandError(msg) from None
    except (AdapterError, CutoffNotFoundError) as error:
        await fail(session, render_id, str(error), log)
        lines = _call_lines(await _calls(session, render_id))
        msg = "\n".join([f"couldn't draw {render_id}: {error}", *lines])
        raise RenderCommandError(msg) from None
    except Exception as error:
        await fail(session, render_id, f"internal error: {type(error).__name__}", log)
        raise


async def _calls(session: AsyncSession, render_id: str) -> list[ModelCall]:
    result = await session.scalars(
        select(ModelCall).where(ModelCall.render_id == render_id).order_by(ModelCall.id)
    )
    return list(result)


def _call_lines(calls: list[ModelCall]) -> list[str]:
    """One line per model call of the render (failed ones and earlier runs too), then their sum."""
    lines = []
    total = sum((call.cost_usd or 0 for call in calls), start=0)
    elapsed_ms = sum(call.elapsed_ms for call in calls)
    for call in calls:
        tokens = (
            f"{call.input_tokens:,} in / {call.output_tokens:,} out"
            if call.input_tokens is not None and call.output_tokens is not None
            else "no usage"
        )
        cost = f"${call.cost_usd:.6f}" if call.cost_usd is not None else "$?"
        detail = f"  ({call.detail})" if call.detail else ""
        lines.append(
            f"  {call.step:<13} {call.model:<44} {call.outcome:<14} {call.elapsed_ms:>7,} ms  "
            f"{tokens:<22} {cost}{detail}"
        )
    lines.append(f"  {'total':<13} {'':<44} {'':<14} {elapsed_ms:>7,} ms  {'':<22} ${total:.6f}")
    return lines


async def _save(images: Storage, render: Render, out_dir: Path) -> list[str]:
    """Copy the image (and its prompt) out of the images bucket into ``out_dir``."""
    if render.image_key is None:
        msg = f"{render.id} has no image"
        raise RenderCommandError(msg)
    data = await images.get(render.image_key)
    extension = render.image_key.rsplit(".", 1)[-1]
    image_path = out_dir / f"{render.id}.{extension}"
    prompt_path = out_dir / f"{render.id}.prompt.txt"
    await asyncio.to_thread(_write, image_path, data, render.image_prompt or "")
    return [
        f"  saved         {image_path} ({len(data):,} bytes)",
        f"  prompt        {prompt_path} (local only: it can echo the book, never commit it)",
    ]


def _write(image_path: Path, data: bytes, prompt: str) -> None:
    image_path.parent.mkdir(parents=True, exist_ok=True)
    image_path.write_bytes(data)
    image_path.with_name(image_path.stem + ".prompt.txt").write_text(prompt, encoding="utf-8")
