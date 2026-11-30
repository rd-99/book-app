"""`bookapp ingest add` end to end: a real commit to the test database, then cleaned up."""

import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import delete

import db
from app.cli import main
from app.settings import Environment, Settings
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
    assert main(["ingest", "add", path, "--skip-canon"], settings=settings) == 0
    out, err = capsys.readouterr()
    assert err == ""
    assert out.startswith("A Test Book by Test Author\n")
    assert "  chapters      3\n" in out
    assert "  paragraphs    30\n" in out
    assert "  words         1,200\n" in out
    assert "  pages         3, 100% coverage\n" in out
    assert "as ready (canon skipped). EPUB stored at epubs/" in out
    assert "cli1p0w" not in out  # book text is never printed

    assert main(["ingest", "add", path, "--skip-canon"], settings=settings) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert "not added: this file is already in the catalog as bk_" in err


def test_without_skip_canon_the_book_stays_processing(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["ingest", "add", write(tmp_path, book_epub("proc"))], settings=settings) == 0
    assert "as processing." in capsys.readouterr().out


def test_a_failed_self_check_prints_the_problems(
    settings: Settings, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tiny = build_epub([Doc("one.xhtml", "<p>Too short.</p>")], [("1", "one.xhtml")])
    assert main(["ingest", "add", write(tmp_path, tiny)], settings=settings) == 1
    out, err = capsys.readouterr()
    assert "  problem: only 2 words of story text\n" in out
    assert "not added: the parser self-check failed" in err


def test_skip_canon_is_refused_in_production(
    database_url: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    production = Settings(
        env=Environment.PRODUCTION, database_url=database_url, storage_local_root=tmp_path
    )
    path = write(tmp_path, book_epub("prod"))
    assert main(["ingest", "add", path, "--skip-canon"], settings=production) == 1
    assert "only allowed when BOOKAPP_ENV is local or test" in capsys.readouterr().err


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
