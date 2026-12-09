"""The ``bookapp`` command (PRODUCT.md §12 "Ingestion"): run by you on the server, not by users.

    bookapp ingest add path/to/book.epub
    bookapp worker                          # process renders until stopped (Ctrl-C, SIGTERM)

Exit codes: 0 added (or the worker stopped), 1 refused or failed, 2 bad usage.
"""

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import make_url

import db
from adapters.storage import Bucket, build_storage
from app.settings import Settings, get_settings
from pipeline.epub import ParseReport
from pipeline.ingest import IngestRefusedError, IngestResult, ingest_epub
from workers import render_worker

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2


def main(argv: Sequence[str] | None = None, *, settings: Settings | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        settings = settings or get_settings()
    except ValidationError as error:
        _error(f"invalid settings: {error}")
        return EXIT_USAGE
    if args.command == "worker":
        logging.basicConfig(level=settings.log_level)
        asyncio.run(render_worker.run(settings))
        return EXIT_OK
    path: Path = args.path
    if not path.is_file():
        _error(f"no such file: {path}")
        return EXIT_USAGE
    return asyncio.run(_ingest_add(path, settings))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bookapp", description="Book app backend commands.")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="manage books in the catalog")
    ingest_commands = ingest.add_subparsers(dest="ingest_command", required=True)
    add = ingest_commands.add_parser(
        "add", help="store, parse and add an EPUB to the catalog (PRODUCT.md §7)"
    )
    add.add_argument("path", type=Path, help="the EPUB file")
    commands.add_parser("worker", help="process queued renders until stopped (PRODUCT.md §12)")
    return parser


async def _ingest_add(path: Path, settings: Settings) -> int:
    data = await asyncio.to_thread(path.read_bytes)
    database_url = settings.database_url.get_secret_value()
    engine = db.create_engine(database_url)
    try:
        async with db.create_session_factory(engine)() as session:
            result = await ingest_epub(
                data,
                session=session,
                storage=build_storage(settings, Bucket.PRIVATE),
            )
    except IngestRefusedError as error:
        if error.report is not None:
            _print(_report_lines(error.report))
        _error(f"not added: {error}")
        return EXIT_FAILED
    except OSError as error:
        where = make_url(database_url).render_as_string(hide_password=True)
        _error(f"can't reach Postgres at {where} ({error}). Is `docker compose up -d db` running?")
        return EXIT_FAILED
    finally:
        await engine.dispose()
    _print(_result_lines(result))
    return EXIT_OK


def _result_lines(result: IngestResult) -> list[str]:
    by = f" by {', '.join(result.authors)}" if result.authors else ""
    return [
        f"{result.title}{by}",
        *_report_lines(result.report),
        f"Added {result.book_id} as {result.status}. EPUB stored at {result.epub_key} (private).",
    ]


def _report_lines(report: ParseReport) -> list[str]:
    """Counts, labels and reasons only: the report never contains book text."""
    if report.page_count:
        pages = f"{report.page_count:,}"
        if report.page_coverage is not None:
            pages += f", {report.page_coverage:.0%} coverage"
        if report.unresolved_page_count:
            pages += f", {report.unresolved_page_count} unresolved"
    else:
        pages = "none (no page list, so page entry is hidden)"
    lines = [
        f"  chapters      {report.chapter_count:,}",
        f"  paragraphs    {report.paragraph_count:,}",
        f"  words         {report.word_count:,}",
        f"  scene breaks  {report.scene_break_count:,}",
        f"  pages         {pages}",
        f"  excluded      {len(report.excluded)} section{'' if len(report.excluded) == 1 else 's'}",
    ]
    lines += [
        f"    - {exclusion.title or exclusion.path}: {exclusion.reason} "
        f"({exclusion.word_count:,} words)"
        for exclusion in report.excluded
    ]
    lines += [f"  warning: {warning}" for warning in report.warnings]
    lines += [f"  problem: {problem}" for problem in report.problems]
    return lines


def _print(lines: list[str]) -> None:
    print("\n".join(lines), flush=True)  # before any error that follows on stderr


def _error(message: str) -> None:
    print(f"bookapp: {message}", file=sys.stderr)
