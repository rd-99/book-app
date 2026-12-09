"""Requesting and drawing renders (PRODUCT.md §10 "The real-time path", "Caching", "Failure
handling"). Database tests run in a rolled-back transaction."""

import dataclasses
from pathlib import Path

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from adapters import AllProvidersFailedError, ModelRef, Outcome
from adapters.fake import FAKE_IMAGE_MODEL
from adapters.fake.image import SCENE_PATH
from adapters.fake.llm import FAKE_LLM
from adapters.storage import Bucket, LocalStorage
from db import ModelCall, Render, RenderStatus, Step
from pipeline.prompt_writer import RESTRAINED
from pipeline.render import (
    Brief,
    CallLog,
    Moment,
    RenderInputs,
    UnknownBookError,
    UnknownRenderError,
    UnknownStyleError,
    draw,
    image_key,
    normalize_tweak,
    regenerate,
    request_render,
    run_render,
    seed_for,
)
from pipeline.window import CutoffNotFoundError, TextWindow, WindowParagraph
from tests.render_helpers import (
    OTHER_STYLE_ID,
    STYLE_ID,
    RecordingLLM,
    RefusingImageModel,
    add_book,
    router_for,
)

pytestmark = pytest.mark.anyio

INPUTS = RenderInputs(
    book_id="bk_0000000000",
    source_sha256="a" * 64,
    cutoff_seq=12,
    style_id=STYLE_ID,
    style_version=1,
    tweak=None,
    prompt_model=FAKE_LLM,
    image_model=FAKE_IMAGE_MODEL,
    variant=0,
)
WINDOW = TextWindow(
    book_title="A Test Book",
    chapter_title="Chapter 1",
    paragraphs=(WindowParagraph(1, "alpha beta"), WindowParagraph(2, "gamma delta")),
)
BRIEF = Brief(style_prompt="ink", tweak=None, seed=1)


# Keys and small rules


@pytest.mark.parametrize(
    ("tweak", "expected"),
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("Make it NIGHT", "make it night"),
        ("  make   it\n night ", "make it night"),
    ],
)
def test_tweaks_are_normalized(tweak: str | None, expected: str | None) -> None:
    assert normalize_tweak(tweak) == expected


def test_the_render_key_is_stable() -> None:
    assert INPUTS.key == dataclasses.replace(INPUTS).key
    assert len(INPUTS.key) == 64


@pytest.mark.parametrize(
    "change",
    [
        {"book_id": "bk_1111111111"},
        {"source_sha256": "b" * 64},  # a re-ingested EPUB misses the cache
        {"cutoff_seq": 13},
        {"style_id": OTHER_STYLE_ID},
        {"style_version": 2},
        {"tweak": "make it night"},
        {"prompt_model": ModelRef(provider="other", model="llm", version="1")},
        {"image_model": ModelRef(provider="other", model="image", version="1")},
        {"variant": 1},
    ],
)
def test_every_input_changes_the_render_key(change: dict[str, object]) -> None:
    assert dataclasses.replace(INPUTS, **change).key != INPUTS.key  # type: ignore[arg-type]


def test_images_are_stored_at_their_render_key() -> None:
    assert image_key(INPUTS.key, "image/png") == f"renders/{INPUTS.key}.png"
    with pytest.raises(ValueError, match="unsupported"):
        image_key(INPUTS.key, "image/gif")


def test_each_variant_gets_its_own_seed() -> None:
    seeds = {seed_for(dataclasses.replace(INPUTS, variant=v).key) for v in range(5)}
    assert len(seeds) == 5


# Drawing and refusals


async def test_draw_writes_one_prompt_and_renders_it() -> None:
    llm, image = RecordingLLM(), RefusingImageModel()
    drawing = await draw(router_for(image, llm=llm), WINDOW, BRIEF)
    assert len(llm.requests) == 1
    assert image.prompts == [drawing.prompt]
    assert drawing.scene.seq in {1, 2}
    assert drawing.image.image == SCENE_PATH.read_bytes()


async def test_a_refusal_gets_one_restrained_prompt_from_the_prompt_writer() -> None:
    llm = RecordingLLM()
    image, fallback = RefusingImageModel("primary", refusals=1), RefusingImageModel("fallback")
    router = router_for(image, fallback, llm=llm)
    log = CallLog()
    drawing = await draw(router, WINDOW, BRIEF, log)

    assert len(llm.requests) == 2
    assert RESTRAINED not in llm.requests[0].messages[-1].content
    assert RESTRAINED in llm.requests[1].messages[-1].content
    assert len(image.prompts) == 2  # the primary drew the restrained prompt
    assert fallback.prompts == []
    assert drawing.image.model == image.model
    assert [(step, attempt.outcome) for step, attempt in log.calls] == [
        (Step.PROMPT_WRITER, Outcome.OK),
        (Step.IMAGE, Outcome.REFUSAL),
        (Step.PROMPT_WRITER, Outcome.OK),
        (Step.IMAGE, Outcome.OK),
    ]


async def test_a_second_refusal_falls_back_to_the_other_provider() -> None:
    llm = RecordingLLM()
    image, fallback = RefusingImageModel("primary", refusals=5), RefusingImageModel("fallback")
    drawing = await draw(router_for(image, fallback, llm=llm), WINDOW, BRIEF)
    assert len(llm.requests) == 2  # rephrased once, not again
    assert len(image.prompts) == 2
    assert len(fallback.prompts) == 1
    assert drawing.image.model == fallback.model


async def test_refusals_everywhere_fail_the_drawing() -> None:
    router = router_for(RefusingImageModel(refusals=5), RefusingImageModel("fb", refusals=5))
    log = CallLog()
    with pytest.raises(AllProvidersFailedError):
        await draw(router, WINDOW, BRIEF, log)
    # The failed draw's calls are all logged, so their cost can still be recorded.
    assert [step for step, _ in log.calls] == [
        Step.PROMPT_WRITER,
        Step.IMAGE,
        Step.PROMPT_WRITER,
        Step.IMAGE,
        Step.IMAGE,
    ]
    outcomes = [attempt.outcome for _, attempt in log.calls]
    assert outcomes[-3:] == [Outcome.OK, Outcome.REFUSAL, Outcome.REFUSAL]


# Requesting renders


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path, Bucket.PRIVATE)


@pytest.fixture
def images(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path, Bucket.IMAGES)


async def test_a_new_moment_is_queued(db_session: AsyncSession, storage: LocalStorage) -> None:
    book_id = await add_book(db_session, storage, "new")
    render = await request_render(db_session, router_for(), Moment(book_id, 5, STYLE_ID))
    assert render.id.startswith("rn_")
    assert (render.status, render.variant, render.cutoff_seq) == (RenderStatus.QUEUED, 0, 5)
    assert render.image_key is None


async def test_the_same_moment_shares_one_render(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id = await add_book(db_session, storage, "same")
    router = router_for()
    first = await request_render(db_session, router, Moment(book_id, 5, STYLE_ID, "Make it Night"))
    again = await request_render(db_session, router, Moment(book_id, 5, STYLE_ID, " make it night"))
    assert again.id == first.id
    assert again.tweak == "make it night"

    others = [
        Moment(book_id, 6, STYLE_ID, "make it night"),
        Moment(book_id, 5, OTHER_STYLE_ID, "make it night"),
        Moment(book_id, 5, STYLE_ID),
    ]
    ids = {(await request_render(db_session, router, moment)).id for moment in others}
    assert first.id not in ids
    assert len(ids) == 3


async def test_a_failed_render_is_queued_again(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id = await add_book(db_session, storage, "failed")
    router = router_for()
    render = await request_render(db_session, router, Moment(book_id, 5, STYLE_ID))
    await db_session.execute(
        update(Render)
        .where(Render.id == render.id)
        .values(status=RenderStatus.FAILED, error="boom", attempts=3)
    )
    again = await request_render(db_session, router, Moment(book_id, 5, STYLE_ID))
    assert again.id == render.id
    assert (again.status, again.error, again.attempts) == (RenderStatus.QUEUED, None, 0)


async def test_unknown_books_styles_and_positions_are_refused(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id = await add_book(db_session, storage, "unknown")  # seqs 1..20
    router = router_for()
    with pytest.raises(UnknownBookError):
        await request_render(db_session, router, Moment("bk_nope", 1, STYLE_ID))
    with pytest.raises(UnknownStyleError):
        await request_render(db_session, router, Moment(book_id, 1, "st_nope"))
    with pytest.raises(CutoffNotFoundError):
        await request_render(db_session, router, Moment(book_id, 21, STYLE_ID))


async def test_regenerate_queues_the_next_variant(
    db_session: AsyncSession, storage: LocalStorage
) -> None:
    book_id = await add_book(db_session, storage, "regen")
    router = router_for()
    first = await request_render(db_session, router, Moment(book_id, 5, STYLE_ID, "rain"))
    second = await regenerate(db_session, router, first.id)
    third = await regenerate(db_session, router, first.id)  # from any variant: the next one
    assert [first.variant, second.variant, third.variant] == [0, 1, 2]
    assert len({first.render_key, second.render_key, third.render_key}) == 3
    assert second.tweak == "rain"
    with pytest.raises(UnknownRenderError):
        await regenerate(db_session, router, "rn_nope")


# Running a render


async def test_running_a_render_stores_its_image(
    db_session: AsyncSession, storage: LocalStorage, images: LocalStorage
) -> None:
    book_id = await add_book(db_session, storage, "run")
    router = router_for()
    render = await request_render(db_session, router, Moment(book_id, 15, STYLE_ID))
    await run_render(db_session, router, images, render)
    await db_session.commit()

    assert render.status is RenderStatus.DONE
    assert render.image_key == f"renders/{render.render_key}.png"
    assert await images.get(render.image_key) == SCENE_PATH.read_bytes()
    assert render.drawn_seq is not None
    assert 11 <= render.drawn_seq <= 15  # chapter 2 starts at 11; never past the cutoff
    assert render.image_prompt
    assert render.prompt_model == str(FAKE_LLM)
    assert render.image_model == str(FAKE_IMAGE_MODEL)
    assert render.finished_at is not None

    calls = (
        await db_session.scalars(select(ModelCall).where(ModelCall.render_id == render.id))
    ).all()
    assert [(call.step, call.outcome) for call in calls] == [
        (Step.PROMPT_WRITER, Outcome.OK),
        (Step.IMAGE, Outcome.OK),
    ]
    assert calls[0].model == str(FAKE_LLM)
    assert calls[0].input_tokens and calls[0].input_tokens > 0
    assert all(call.cost_usd == 0 for call in calls)
