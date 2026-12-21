"""The ``bookapp`` command (PRODUCT.md §12 "Ingestion"): run by you on the server, not by users.

    bookapp ingest add path/to/book.epub --source-site "Project Gutenberg" --source-url https://...
    bookapp worker                          # process renders until stopped (Ctrl-C, SIGTERM)
    bookapp render <book_id> <seq> --style anime    # draw one moment now (app/render_cli.py)
    bookapp styles publish-previews         # store the preset styles' preview pictures (§9)
    bookapp maintenance purge-position-text # delete locate text past its retention (§12)

Exit codes: 0 done (added, drawn, published, purged, or the worker stopped), 1 refused or
failed, 2 bad usage.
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
from app.render_cli import DEFAULT_OUT_DIR, RenderArgs, RenderCommandError, render_command
from app.settings import Settings, get_settings
from pipeline.epub import ParseReport
from pipeline.ingest import IngestRefusedError, IngestResult, Source, ingest_epub
from pipeline.locate import purge_position_text
from pipeline.styles import publish_previews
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
    if args.command == "render":
        return _render(args, settings)
    if args.command == "styles":
        return asyncio.run(_publish_previews(settings))
    if args.command == "maintenance":
        return asyncio.run(_purge_position_text(settings))
    return _add(args, settings)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bookapp", description="Book app backend commands.")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="manage books in the catalog")
    ingest_commands = ingest.add_subparsers(dest="ingest_command", required=True)
    add = ingest_commands.add_parser(
        "add", help="store, parse and add an EPUB to the catalog (PRODUCT.md §7)"
    )
    add.add_argument("path", type=Path, help="the EPUB file")
    add.add_argument("--source-site", help='where it was downloaded, e.g. "Project Gutenberg"')
    add.add_argument("--source-url", help="the address of the exact file that was downloaded")
    commands.add_parser("worker", help="process queued renders until stopped (PRODUCT.md §12)")
    render = commands.add_parser(
        "render", help="draw one moment now, without a worker, and save the image locally"
    )
    render.add_argument("book_id", help="a ready book, e.g. bk_9qwtyj0m9a")
    render.add_argument("seq", type=int, help="the reader's position (a paragraph seq)")
    render.add_argument("--style", required=True, help="a style, e.g. anime or st_anime")
    render.add_argument("--tweak", help='e.g. "make it night"')
    render.add_argument("--variant", type=int, default=0, help="0 first, then 1, 2, ...")
    render.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help=f"where to save (default {DEFAULT_OUT_DIR})",
    )
    render.add_argument(
        "--record-fixtures",
        action="store_true",
        help="save the prompt writer's answers as fake-LLM fixtures (BOOKAPP_FAKE_FIXTURES_DIR)",
    )
    styles = commands.add_parser("styles", help="manage the preset art styles")
    styles_commands = styles.add_subparsers(dest="styles_command", required=True)
    styles_commands.add_parser(
        "publish-previews",
        help="store the presets' preview pictures, so GET /v1/styles can show them",
    )
    maintenance = commands.add_parser("maintenance", help="housekeeping, run on a schedule")
    maintenance_commands = maintenance.add_subparsers(dest="maintenance_command", required=True)
    maintenance_commands.add_parser(
        "purge-position-text",
        help="delete what readers sent to locate once it's past its retention (PRODUCT.md §12)",
    )
    return parser


def _add(args: argparse.Namespace, settings: Settings) -> int:
    path: Path = args.path
    if not path.is_file():
        _error(f"no such file: {path}")
        return EXIT_USAGE
    source = Source(site=args.source_site, url=args.source_url)
    if source.url is not None and not source.url.startswith(("http://", "https://")):
        _error(f"--source-url must be a web address: {source.url}")
        return EXIT_USAGE
    return asyncio.run(_ingest_add(path, source, settings))


def _render(args: argparse.Namespace, settings: Settings) -> int:
    render_args = RenderArgs(
        book_id=args.book_id,
        seq=args.seq,
        style=args.style,
        tweak=args.tweak,
        variant=args.variant,
        out_dir=args.out,
        record_fixtures=args.record_fixtures,
    )
    try:
        lines = asyncio.run(render_command(render_args, settings))
    except RenderCommandError as error:
        _error(str(error))
        return EXIT_FAILED
    _print(lines)
    return EXIT_OK


async def _ingest_add(path: Path, source: Source, settings: Settings) -> int:
    data = await asyncio.to_thread(path.read_bytes)
    database_url = settings.database_url.get_secret_value()
    engine = db.create_engine(database_url)
    try:
        async with db.create_session_factory(engine)() as session:
            result = await ingest_epub(
                data,
                session=session,
                storage=build_storage(settings, Bucket.PRIVATE),
                source=source,
            )
    except IngestRefusedError as error:
        if error.report is not None:
            _print(_report_lines(error.report))
        _error(f"not added: {error}")
        return EXIT_FAILED
    except OSError as error:
        _error(_unreachable(database_url, error))
        return EXIT_FAILED
    finally:
        await engine.dispose()
    _print(_result_lines(result, source))
    return EXIT_OK


async def _publish_previews(settings: Settings) -> int:
    database_url = settings.database_url.get_secret_value()
    engine = db.create_engine(database_url)
    try:
        async with db.create_session_factory(engine)() as session:
            try:
                await session.connection()
            except OSError as error:
                _error(_unreachable(database_url, error))
                return EXIT_FAILED
            count = await publish_previews(session, build_storage(settings, Bucket.IMAGES))
    finally:
        await engine.dispose()
    _print([f"{count} preset styles have a preview picture"])
    return EXIT_OK


async def _purge_position_text(settings: Settings) -> int:
    days = settings.position_text_retention_days
    database_url = settings.database_url.get_secret_value()
    engine = db.create_engine(database_url)
    try:
        async with db.create_session_factory(engine)() as session:
            cleared = await purge_position_text(session, days)
    except OSError as error:
        _error(_unreachable(database_url, error))
        return EXIT_FAILED
    finally:
        await engine.dispose()
    requests = "request" if cleared == 1 else "requests"
    _print([f"Deleted the text of {cleared:,} position {requests} older than {days} days."])
    return EXIT_OK


def _unreachable(database_url: str, error: OSError) -> str:
    where = make_url(database_url).render_as_string(hide_password=True)
    return f"can't reach Postgres at {where} ({error}). Is `docker compose up -d db` running?"


def _result_lines(result: IngestResult, source: Source) -> list[str]:
    by = f" by {', '.join(result.authors)}" if result.authors else ""
    if source.site or source.url:
        came_from = (
            f"  source        {' · '.join(part for part in (source.site, source.url) if part)}"
        )
    else:
        came_from = "  warning: no source recorded (--source-site, --source-url)"
    return [
        f"{result.title}{by}",
        *_report_lines(result.report),
        came_from,
        f"Added {result.book_id} to the public shelf as {result.status}. "
        f"EPUB stored at {result.epub_key} (private).",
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
