"""``POST /v1/books/{book}/locate`` end to end (PRODUCT.md §7 "Resolving a position", §12 "API
surface"): text off a page, a typed phrase, a page number and a chapter point.

The API commits for real, so each test adds its own book and deletes it afterwards.
"""

import asyncio
import hashlib
import re
import time
from collections.abc import Awaitable, Callable, Iterator
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

import db
from adapters.storage import Bucket, LocalStorage
from app.main import create_app
from app.routers.locate import CandidateOut, ChapterOut, LocateOut
from app.settings import Environment, Settings
from db import Paragraph, PositionInput, PositionRequest, Render
from pipeline.ingest import ingest_epub
from tests.epub_builder import Doc, build_epub, paragraphs, words
from tests.render_helpers import delete_books
from tests.test_ingest import book_epub

REPO_ROOT = Path(__file__).resolve().parents[2]
TWISTED_LOVE = "Twisted_Love.epub"  # test book 1: local only, gitignored
MAX_SECONDS = 1.0  # PRODUCT.md §7: under 1 s from server match to response
# Synthetic book words look like "locabc2p3w12": any of them in a response is leaked book text.
BOOK_WORD = re.compile(r"\b\w+p\d+w\d+\b")

type AddBook = Callable[[bytes], str]


async def with_session[T](settings: Settings, work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    """Run ``work`` in its own session on the test database, outside the app."""
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            return await work(session)
    finally:
        await engine.dispose()


@pytest.fixture
def settings(database_url: str, tmp_path: Path) -> Settings:
    return Settings(env=Environment.TEST, database_url=database_url, storage_local_root=tmp_path)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def tag(request: pytest.FixtureRequest) -> str:
    """Letters unique to the test, so its synthetic book's words (and file) are its own."""
    digest = hashlib.sha256(request.node.nodeid.encode()).hexdigest()
    return "loc" + "".join(chr(ord("a") + int(char, 16)) for char in digest[:10])


@pytest.fixture
def add_book(settings: Settings) -> Iterator[AddBook]:
    """Ingest an EPUB for real (the API reads committed data). Deleted after the test."""
    book_ids: list[str] = []
    storage = LocalStorage(settings.storage_local_root, Bucket.PRIVATE)

    async def ingest(session: AsyncSession, data: bytes) -> str:
        return (await ingest_epub(data, session=session, storage=storage)).book_id

    def add(data: bytes) -> str:
        book_id = asyncio.run(with_session(settings, lambda session: ingest(session, data)))
        book_ids.append(book_id)
        return book_id

    yield add

    async def delete() -> None:
        engine = db.create_engine(settings.database_url.get_secret_value())
        try:
            await delete_books(engine, book_ids)
        finally:
            await engine.dispose()

    asyncio.run(delete())


@pytest.fixture
def book_id(add_book: AddBook, tag: str) -> str:
    """Three chapters of ten 40-word paragraphs (seq 1..30), no page list."""
    return add_book(book_epub(tag))


@pytest.fixture
def paged_book_id(add_book: AddBook, tag: str) -> str:
    """The same book with print pages "1", "2", "3", one starting each chapter."""
    return add_book(book_epub(tag, pages=True))


def page(tag: str, chapter: int, first: int, last: int) -> str:
    """Paragraphs ``first..last`` (0-based) of a chapter of ``book_epub(tag)``, as OCR lines."""
    return "\n".join(words(f"{tag}{chapter}p{i}") for i in range(first, last + 1))


def locate(client: TestClient, book_id: str, **body: object) -> httpx2.Response:
    return client.post(f"/v1/books/{book_id}/locate", json=body)


async def stored(session: AsyncSession, book_id: str) -> list[PositionRequest]:
    rows = await session.scalars(
        select(PositionRequest)
        .where(PositionRequest.book_id == book_id)
        .order_by(PositionRequest.created_at)
    )
    return list(rows)


def test_text_off_a_page_resolves_to_one_place_to_confirm(
    client: TestClient, book_id: str, tag: str
) -> None:
    # Chapter 2, paragraphs 3-5: seq 14..16, and the cutoff is the bottom of the page.
    response = locate(client, book_id, input="photo", text=page(tag, 2, 3, 5))
    assert response.status_code == 200
    body = response.json()
    assert body["request_id"].startswith("pr_")
    assert body["confidence"] == "high"
    assert body["candidates"] == [
        {
            "seq": 16,
            "label": "Chapter 2 · 60% in",
            "chapter": {"id": "c2", "order": 2, "title": "Chapter 2"},
            "page": None,
        }
    ]


def test_a_typed_phrase_with_a_typo_resolves_to_its_paragraph(
    client: TestClient, book_id: str, tag: str
) -> None:
    typed = " ".join(words(f"{tag}3p9").split()[30:36]).replace("w3", "w8", 1)
    body = locate(client, book_id, input="phrase", text=typed).json()
    assert body["confidence"] == "high"
    (candidate,) = body["candidates"]
    assert (candidate["seq"], candidate["chapter"]["id"]) == (30, "c3")
    assert candidate["label"] == "Chapter 3 · 100% in"


def test_text_that_sits_in_two_places_offers_both(
    client: TestClient, add_book: AddBook, tag: str
) -> None:
    refrain = f"<p>{words(f'{tag}refrainp0')}</p>"
    docs = [
        Doc(f"ch{i}.xhtml", f'<section id="s{i}"><h1>Chapter {i}</h1>{body}</section>')
        for i, body in enumerate(
            [
                paragraphs(f"{tag}1") + refrain,  # seq 1..11
                paragraphs(f"{tag}2"),  # seq 12..21
                paragraphs(f"{tag}3") + refrain,  # seq 22..32
            ],
            start=1,
        )
    ]
    toc = [(f"Chapter {i}", f"ch{i}.xhtml#s{i}") for i in (1, 2, 3)]
    book_id = add_book(build_epub(docs, toc))

    body = locate(client, book_id, input="photo", text=words(f"{tag}refrainp0")).json()
    assert body["confidence"] == "medium"
    assert sorted((c["seq"], c["chapter"]["id"]) for c in body["candidates"]) == [
        (11, "c1"),
        (32, "c3"),
    ]
    assert len({c["label"] for c in body["candidates"]}) == 2  # told apart on the cards


def test_text_from_another_book_is_low_with_nothing_to_confirm(
    client: TestClient, book_id: str
) -> None:
    response = locate(client, book_id, input="photo", text=page("elsewhere", 1, 0, 2))
    assert response.status_code == 200
    assert response.json()["confidence"] == "low"
    assert response.json()["candidates"] == []
    too_short = locate(client, book_id, input="phrase", text="only three words")
    assert (too_short.status_code, too_short.json()["confidence"]) == (200, "low")


def test_a_page_number_on_a_book_without_a_page_list_is_422(
    client: TestClient, book_id: str
) -> None:
    response = locate(client, book_id, input="page", text="2")
    assert response.status_code == 422
    (error,) = response.json()["detail"]
    assert error["loc"] == ["body", "input"]
    assert error["msg"] == "this book has no page numbers"


def test_a_page_number_resolves_to_the_end_of_that_page(
    client: TestClient, paged_book_id: str
) -> None:
    # Page 3 starts with chapter 3 (seq 21), so page 2 ends at seq 20.
    body = locate(client, paged_book_id, input="page", text="2").json()
    assert body["confidence"] == "high"
    assert body["candidates"] == [
        {
            "seq": 20,
            "label": "Chapter 2 · p. 2",
            "chapter": {"id": "c2", "order": 2, "title": "Chapter 2"},
            "page": "2",
        }
    ]
    last = locate(client, paged_book_id, input="page", text="3").json()
    assert last["candidates"][0]["seq"] == 30

    unknown = locate(client, paged_book_id, input="page", text="99")
    assert unknown.status_code == 422
    assert unknown.json()["detail"][0]["loc"] == ["body", "text"]
    assert unknown.json()["detail"][0]["msg"] == "not a page in this book"


def test_matched_text_is_labeled_with_its_page_when_the_book_has_pages(
    client: TestClient, paged_book_id: str, tag: str
) -> None:
    body = locate(client, paged_book_id, input="photo", text=page(tag, 2, 3, 5)).json()
    (candidate,) = body["candidates"]
    assert (candidate["seq"], candidate["page"]) == (16, "2")
    assert candidate["label"] == "Chapter 2 · p. 2"


@pytest.mark.parametrize(("point", "seq"), [("start", 11), ("middle", 15), ("end", 20)])
def test_a_chapter_point_is_that_point_and_always_confirmed(
    client: TestClient, book_id: str, point: str, seq: int
) -> None:
    body = locate(client, book_id, input="chapter", chapter_id="c2", point=point).json()
    assert body["confidence"] == "medium"  # coarse: never one tap away from a render
    (candidate,) = body["candidates"]
    assert (candidate["seq"], candidate["chapter"]["id"]) == (seq, "c2")


def test_an_unknown_chapter_is_422(client: TestClient, book_id: str) -> None:
    response = locate(client, book_id, input="chapter", chapter_id="c9", point="start")
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "chapter_id"]


def test_an_unknown_book_is_404(client: TestClient) -> None:
    response = locate(client, "bk_nope", input="phrase", text="five words of some book")
    assert (response.status_code, response.json()) == (404, {"detail": "book not found"})


@pytest.mark.parametrize(
    "body",
    [
        {"input": "photo"},  # nothing to match
        {"input": "phrase", "text": "  \n "},
        {"input": "page"},
        {"input": "chapter", "chapter_id": "c1"},  # no point
        {"input": "chapter", "point": "start"},
        {"input": "chapter", "chapter_id": "c1", "point": "nearly done"},
        {"input": "describe", "text": "the night of the masquerade"},  # deferred
        {"input": "photo", "text": "x" * 20_001},
        {"input": "photo", "text": "some words", "footer_hint": "x" * 201},
        {"input": "photo", "text": "some words", "seq": 12},  # no extra fields
        {"text": "some words"},
    ],
)
def test_bad_bodies_are_422(client: TestClient, book_id: str, body: dict[str, object]) -> None:
    assert locate(client, book_id, **body).status_code == 422


def test_no_response_carries_book_text(
    client: TestClient, paged_book_id: str, tag: str, settings: Settings
) -> None:
    book_id = paged_book_id
    phrase = " ".join(words(f"{tag}1p4").split()[10:17])
    answers = [
        locate(client, book_id, input="photo", text=page(tag, 2, 3, 5), footer_hint="42%"),
        locate(client, book_id, input="phrase", text=phrase),
        locate(client, book_id, input="photo", text=page("elsewhere", 1, 0, 2)),
        locate(client, book_id, input="page", text="2"),
        locate(client, book_id, input="chapter", chapter_id="c3", point="middle"),
    ]
    refusals = [
        locate(client, book_id, input="page", text="99"),
        locate(client, book_id, input="chapter", chapter_id="c9", point="end"),
        locate(client, "bk_nope", input="page", text="2"),
    ]

    async def paragraph_texts(session: AsyncSession) -> list[str]:
        rows = await session.scalars(select(Paragraph.text).where(Paragraph.book_id == book_id))
        return list(rows)

    texts = asyncio.run(with_session(settings, paragraph_texts))
    assert len(texts) == 30

    for response in answers:
        assert response.status_code == 200
        body = response.json()
        assert set(body) == set(LocateOut.model_fields)
        for candidate in body["candidates"]:
            assert set(candidate) == set(CandidateOut.model_fields)
            assert set(candidate["chapter"]) == set(ChapterOut.model_fields)
    assert sum(len(response.json()["candidates"]) for response in answers) == 4
    for response in answers + refusals:
        assert not BOOK_WORD.search(response.text)
        assert not any(text in response.text for text in texts)
        assert phrase not in response.text  # not even the reader's own words come back


def test_every_answered_request_is_stored_and_nothing_else_changes(
    client: TestClient, book_id: str, tag: str, settings: Settings
) -> None:
    text = page(tag, 2, 3, 5)
    photo = locate(client, book_id, input="photo", text=text, footer_hint="Location 12 of 30")
    chapter = locate(client, book_id, input="chapter", chapter_id="c1", point="end")
    low = locate(client, book_id, input="phrase", text="five words of another book")
    # Refused requests aren't stored.
    assert locate(client, book_id, input="page", text="2").status_code == 422
    assert locate(client, book_id, input="chapter", chapter_id="c9", point="end").status_code == 422

    async def server_side(session: AsyncSession) -> tuple[list[PositionRequest], int | None]:
        renders = await session.scalar(
            select(func.count()).select_from(Render).where(Render.book_id == book_id)
        )
        return await stored(session, book_id), renders

    rows, renders = asyncio.run(with_session(settings, server_side))
    assert [row.id for row in rows] == [r.json()["request_id"] for r in (photo, chapter, low)]
    first, second, third = rows

    assert first.input is PositionInput.PHOTO
    assert first.raw_text == text  # as sent, line breaks intact
    assert first.footer_hint == "Location 12 of 30"
    assert first.candidates == [
        {"seq": 16, "first_seq": 14, "confidence": 1.0, "matched_words": 120}
    ]
    assert (first.band, first.confidence) == ("high", 1.0)

    assert second.input is PositionInput.CHAPTER
    assert second.raw_text == "c1 end"
    assert second.candidates == [
        {"seq": 10, "first_seq": 10, "confidence": None, "matched_words": None}
    ]
    assert (second.band, second.confidence) == ("medium", None)

    assert (third.band, third.candidates, third.confidence) == ("low", [], None)

    # Locating never confirms a position or moves progress, and never starts a render.
    assert [(row.confirmed, row.resolved_seq) for row in rows] == [(False, None)] * 3
    assert renders == 0


def test_a_phrase_and_a_page_from_test_book_1(
    client: TestClient, add_book: AddBook, settings: Settings
) -> None:
    """RUT-21: a phrase from test book 1 is high confidence, in the right chapter."""
    path = REPO_ROOT / TWISTED_LOVE
    if not path.exists():
        pytest.skip(f"{TWISTED_LOVE} isn't in the repo root (local-only test)")
    book_id = add_book(path.read_bytes())

    async def paragraph_rows(session: AsyncSession) -> list[tuple[int, str, str]]:
        rows = await session.execute(
            select(Paragraph.seq, Paragraph.chapter_id, Paragraph.text)
            .where(Paragraph.book_id == book_id)
            .order_by(Paragraph.seq)
        )
        return [(seq, chapter_id, text) for seq, chapter_id, text in rows]

    rows = asyncio.run(with_session(settings, paragraph_rows))
    long_enough = [row for row in rows if len(row[2].split()) >= 30]
    picked = long_enough[:: len(long_enough) // 20][:20]
    assert len({chapter_id for _, chapter_id, _ in picked}) > 5

    locate(client, book_id, input="phrase", text="warm the index before timing")
    slowest = 0.0
    for seq, chapter_id, text in picked:
        phrase = " ".join(text.split()[8:20])
        started = time.perf_counter()
        response = locate(client, book_id, input="phrase", text=phrase)
        slowest = max(slowest, time.perf_counter() - started)
        body = response.json()
        assert body["confidence"] == "high", seq
        (candidate,) = body["candidates"]
        assert (candidate["seq"], candidate["chapter"]["id"]) == (seq, chapter_id)
        assert candidate["page"] is None  # test book 1 has no page list
        assert phrase not in response.text

    # A page-sized run of paragraphs, as a photo: the cutoff is its last paragraph.
    first = len(rows) // 2
    run = rows[first : first + 6]
    photo = locate(client, book_id, input="photo", text="\n".join(text for _, _, text in run))
    assert photo.json()["confidence"] == "high"
    assert photo.json()["candidates"][0]["seq"] == run[-1][0]
    assert slowest < MAX_SECONDS

    assert locate(client, book_id, input="page", text="12").status_code == 422
