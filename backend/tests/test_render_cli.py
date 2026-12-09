"""`bookapp render` on fakes: a real commit to the test database, then cleaned up."""

import asyncio
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import select

import db
from adapters.fake.image import SCENE_PATH
from adapters.storage import Bucket, LocalStorage
from app.cli import main
from app.render_cli import style_id
from app.settings import Environment, Settings
from db import ModelCall, Render, RenderStatus
from tests.render_helpers import add_book, delete_books

# Synthetic book words look like "clia0p3w12": any of them in the output is leaked book text.
BOOK_WORD = re.compile(r"\b\w+p\d+w\d+\b")


@pytest.fixture
def settings(database_url: str, tmp_path: Path) -> Settings:
    return Settings(
        env=Environment.TEST,
        database_url=database_url,
        storage_local_root=tmp_path / "storage",
        fake_fixtures_dir=tmp_path / "fixtures",
    )


@pytest.fixture
def book_id(settings: Settings, request: pytest.FixtureRequest) -> Iterator[str]:
    tag = "cli" + re.sub(r"[^a-z]", "", request.node.name.lower())[-12:]
    book_id = asyncio.run(_add(settings, tag))
    yield book_id
    asyncio.run(_delete(settings, book_id))


async def _add(settings: Settings, tag: str) -> str:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            storage = LocalStorage(settings.storage_local_root, Bucket.PRIVATE)
            return await add_book(session, storage, tag)
    finally:
        await engine.dispose()


async def _delete(settings: Settings, book_id: str) -> None:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        await delete_books(engine, [book_id])
    finally:
        await engine.dispose()


async def _render_and_calls(settings: Settings, book_id: str) -> tuple[Render, list[ModelCall]]:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            render = await session.scalar(select(Render).where(Render.book_id == book_id))
            assert render is not None
            calls = await session.scalars(
                select(ModelCall).where(ModelCall.render_id == render.id).order_by(ModelCall.id)
            )
            return render, list(calls)
    finally:
        await engine.dispose()


def test_style_names_become_style_ids() -> None:
    assert style_id("anime") == "st_anime"
    assert style_id("st_anime") == "st_anime"
    assert style_id("Oil-Painting") == "st_oil_painting"


def test_render_draws_saves_and_prints_each_call(
    settings: Settings, book_id: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out_dir = tmp_path / "out"
    args = ["render", book_id, "15", "--style", "watercolor", "--out", str(out_dir)]
    assert main([*args, "--tweak", "Make it  NIGHT"], settings=settings) == 0
    out, err = capsys.readouterr()
    assert err == ""
    assert "A Test Book · seq 15 · st_watercolor · tweak 'make it night' · variant 0" in out
    assert re.search(r"prompt_writer +fake/fake-llm@1 +ok +[\d,]+ ms +[\d,]+ in / \d+ out", out)
    assert re.search(r"image +fake/fake-image@1 +ok", out)
    assert re.search(r"total .* \$0\.000000", out)
    assert not BOOK_WORD.search(out)  # book text is never printed

    render, calls = asyncio.run(_render_and_calls(settings, book_id))
    assert render.status is RenderStatus.DONE
    assert [call.step for call in calls] == ["prompt_writer", "image"]
    assert (out_dir / f"{render.id}.png").read_bytes() == SCENE_PATH.read_bytes()
    assert (out_dir / f"{render.id}.prompt.txt").read_text() == render.image_prompt

    # The same moment again is a cache hit: no new model calls.
    assert main([*args, "--tweak", "make it night"], settings=settings) == 0
    out, _ = capsys.readouterr()
    assert f"already drawn: render {render.id} came from the cache, $0" in out
    assert len(asyncio.run(_render_and_calls(settings, book_id))[1]) == 2


def test_record_fixtures_saves_the_prompt_writers_answer(
    settings: Settings, book_id: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["render", book_id, "12", "--style", "anime", "--out", str(tmp_path / "out")]
    assert main([*args, "--record-fixtures"], settings=settings) == 0
    out, _ = capsys.readouterr()
    assert f"fixtures      1 recorded under {settings.fake_fixtures_dir}" in out
    assert settings.fake_fixtures_dir is not None
    [fixture] = settings.fake_fixtures_dir.glob("prompt_writer/v*/*.json")
    assert '"image_prompt"' in fixture.read_text()


def test_record_fixtures_needs_a_fixtures_dir(
    database_url: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = Settings(
        env=Environment.TEST, database_url=database_url, storage_local_root=tmp_path
    )
    args = ["render", "bk_0000000000", "1", "--style", "anime", "--record-fixtures"]
    assert main(args, settings=settings) == 1
    assert "BOOKAPP_FAKE_FIXTURES_DIR" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["bk_0000000000", "1", "--style", "anime"], "no ready book bk_0000000000"),
        (["{book}", "1", "--style", "crayon"], "no style st_crayon"),
        (["{book}", "9999", "--style", "anime"], "has no paragraph at seq 9999"),
    ],
)
def test_bad_moments_are_refused(
    settings: Settings,
    book_id: str,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    message: str,
) -> None:
    args = [arg.replace("{book}", book_id) for arg in args]
    assert main(["render", *args], settings=settings) == 1
    assert message in capsys.readouterr().err
