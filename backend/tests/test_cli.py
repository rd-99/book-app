"""`bookapp ingest add` and `bookapp maintenance` end to end: real commits to the test database,
then cleaned up."""

import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import delete, select

import db
from adapters.storage import Bucket, LocalStorage
from app.cli import main
from app.settings import Environment, Settings
from db import PositionInput, PositionRequest
from pipeline.ingest import ingest_epub
from tests.epub_builder import Doc, build_epub
from tests.test_ingest import book_epub


@pytest.fixture
def settings(database_url: str, tmp_path: Path) -> Iterator[Settings]:
    yield Settings(env=Environment.TEST, database_url=database_url, storage_local_root=tmp_path)
    asyncio.run(_delete_books(database_url))  # the CLI commits for real


async def _delete_books(url: str) -> None:
    engine = db.create_engine(url)
    try:
        async with engine.begin() as connection:
            await connection.execute(delete(db.Book))  # children cascade
    finally:
        await engine.dispose()


def write(tmp_path: Path, data: bytes, name: str = "book.epub") -> str:
    path = tmp_path / "in" / name
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(data)
    return str(path)


def test_add_prints_the_report_and_refuses_a_second_add(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = write(tmp_path, book_epub("cli", pages=True))
    assert main(["ingest", "add", path], settings=settings) == 0
    out, err = capsys.readouterr()
    assert err == ""
    assert out.startswith("A Test Book by Test Author\n")
    assert "  chapters      3\n" in out
    assert "  paragraphs    30\n" in out
    assert "  words         1,200\n" in out
    assert "  pages         3, 100% coverage\n" in out
    assert "as ready. EPUB stored at epubs/" in out
    assert "cli1p0w" not in out  # book text is never printed

    assert main(["ingest", "add", path], settings=settings) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert "not added: this file is already in the catalog as bk_" in err


def test_a_failed_self_check_prints_the_problems(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tiny = build_epub([Doc("one.xhtml", "<p>Too short.</p>")], [("1", "one.xhtml")])
    assert main(["ingest", "add", write(tmp_path, tiny)], settings=settings) == 1
    out, err = capsys.readouterr()
    assert "  problem: only 2 words of story text\n" in out
    assert "not added: the parser self-check failed" in err


def test_a_missing_file_is_a_usage_error(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["ingest", "add", str(tmp_path / "nope.epub")], settings=settings) == 2
    assert "no such file" in capsys.readouterr().err


def test_bad_arguments_exit_with_usage(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["ingest"])
    assert exit_info.value.code == 2
    assert "usage: bookapp ingest" in capsys.readouterr().err


def test_an_unreachable_database_is_reported_without_the_password(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = Settings(
        env=Environment.TEST,
        database_url="postgresql+asyncpg://bookapp:s3cret@127.0.0.1:1/bookapp",
        storage_local_root=tmp_path,
    )
    assert main(["ingest", "add", write(tmp_path, book_epub("down"))], settings=settings) == 1
    err = capsys.readouterr().err
    assert "can't reach Postgres at postgresql+asyncpg://bookapp:***@127.0.0.1:1/bookapp" in err
    assert "s3cret" not in err


async def _add_position_requests(settings: Settings, ages_in_days: dict[str, int]) -> None:
    """A book and one stored locate request per ID, each created that many days ago."""
    engine = db.create_engine(settings.database_url.get_secret_value())
    storage = LocalStorage(settings.storage_local_root, Bucket.PRIVATE)
    try:
        async with db.create_session_factory(engine)() as session:
            book = await ingest_epub(book_epub("purge"), session=session, storage=storage)
            session.add_all(
                PositionRequest(
                    id=request_id,
                    book_id=book.book_id,
                    input=PositionInput.PHOTO,
                    raw_text="what the page said",
                    footer_hint="42%",
                    candidates=[{"seq": 4}],
                    band="high",
                    confidence=0.9,
                    created_at=datetime.now(UTC) - timedelta(days=days),
                )
                for request_id, days in ages_in_days.items()
            )
            await session.commit()
    finally:
        await engine.dispose()


async def _position_requests(settings: Settings) -> dict[str, PositionRequest]:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            return {row.id: row for row in await session.scalars(select(PositionRequest))}
    finally:
        await engine.dispose()


def test_purge_deletes_position_text_past_its_retention_and_keeps_the_rows(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    asyncio.run(_add_position_requests(settings, {"pr_old": 91, "pr_older": 400, "pr_new": 89}))

    assert main(["maintenance", "purge-position-text"], settings=settings) == 0
    out, err = capsys.readouterr()
    assert err == ""
    assert out == "Deleted the text of 2 position requests older than 90 days.\n"

    rows = asyncio.run(_position_requests(settings))
    assert set(rows) == {"pr_old", "pr_older", "pr_new"}  # the rows stay, for the metrics
    for request_id in ("pr_old", "pr_older"):
        assert (rows[request_id].raw_text, rows[request_id].footer_hint) == (None, None)
        assert rows[request_id].candidates == [{"seq": 4}]
        assert rows[request_id].confidence == 0.9
    assert (rows["pr_new"].raw_text, rows["pr_new"].footer_hint) == ("what the page said", "42%")

    assert main(["maintenance", "purge-position-text"], settings=settings) == 0
    assert capsys.readouterr().out == (
        "Deleted the text of 0 position requests older than 90 days.\n"
    )


def test_purge_uses_the_retention_setting(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    asyncio.run(_add_position_requests(settings, {"pr_week": 8, "pr_today": 0}))
    shorter = settings.model_copy(update={"position_text_retention_days": 7})
    assert main(["maintenance", "purge-position-text"], settings=shorter) == 0
    assert capsys.readouterr().out == "Deleted the text of 1 position request older than 7 days.\n"
    rows = asyncio.run(_position_requests(settings))
    assert rows["pr_week"].raw_text is None
    assert rows["pr_today"].raw_text == "what the page said"


def test_maintenance_needs_a_command_and_a_database(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["maintenance"])
    assert exit_info.value.code == 2
    assert "usage: bookapp maintenance" in capsys.readouterr().err

    settings = Settings(
        env=Environment.TEST,
        database_url="postgresql+asyncpg://bookapp:s3cret@127.0.0.1:1/bookapp",
        storage_local_root=tmp_path,
    )
    assert main(["maintenance", "purge-position-text"], settings=settings) == 1
    err = capsys.readouterr().err
    assert "can't reach Postgres at postgresql+asyncpg://bookapp:***@127.0.0.1:1/bookapp" in err
    assert "s3cret" not in err
