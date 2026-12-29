"""Bring your own book, end to end (PRODUCT.md §7 "Where books come from"; §12 "API surface":
Import): ``POST /v1/books``, ``DELETE /v1/books/{book}``, and who can see an imported book.

The API commits for real, so every book a test makes is deleted afterwards. Requests come from
the built-in reader unless a test says another one is asking (``asking_as``).
"""

import asyncio
import hashlib
import io
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

import db
from adapters import build_router
from adapters.storage import Bucket, LocalStorage
from app.dependencies import get_reader
from app.main import create_app
from app.settings import Environment, Settings
from db import LOCAL_READER_ID, Book, Ownership, User
from pipeline.ingest import epub_key, ingest_epub
from tests.epub_builder import AES, Doc, build_epub, encryption_xml
from tests.helpers import stored_files
from tests.render_helpers import STYLE_ID
from tests.test_ingest import book_epub
from tests.test_locate_api import BOOK_WORD, with_session
from workers.render_worker import process_one

OTHER_READER = "us_importother"
MAX_UPLOAD_MB = 1
LIVE_ACTIVITY = "b2" * 40


@pytest.fixture
def settings(database_url: str, tmp_path: Path) -> Settings:
    return Settings(
        env=Environment.TEST,
        database_url=database_url,
        storage_local_root=tmp_path,
        max_upload_mb=MAX_UPLOAD_MB,
    )


@pytest.fixture
def app(settings: Settings) -> Iterator[FastAPI]:
    """The API, with a second reader to ask as. Readers' own books are deleted afterwards."""

    async def add_reader(session: AsyncSession) -> None:
        session.add(User(id=OTHER_READER))
        await session.commit()

    async def clean_up(session: AsyncSession) -> None:
        await session.execute(delete(Book).where(Book.ownership == Ownership.PRIVATE))
        await session.execute(delete(User).where(User.id == OTHER_READER))
        await session.commit()

    asyncio.run(with_session(settings, add_reader))
    yield create_app(settings)
    asyncio.run(with_session(settings, clean_up))


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


@pytest.fixture
def tag(request: pytest.FixtureRequest) -> str:
    """Letters unique to the test, so its books' words and files are its own."""
    digest = hashlib.sha256(request.node.nodeid.encode()).hexdigest()
    return "imp" + "".join(chr(ord("a") + int(char, 16)) for char in digest[:10])


@pytest.fixture
def add_to_shelf(settings: Settings) -> Iterator[Callable[[bytes], str]]:
    """Put a file on the public shelf, as ``bookapp ingest add`` does."""
    book_ids: list[str] = []
    storage = LocalStorage(settings.storage_local_root, Bucket.PRIVATE)

    async def ingest(session: AsyncSession, data: bytes) -> str:
        return (await ingest_epub(data, session=session, storage=storage)).book_id

    def add(data: bytes) -> str:
        book_ids.append(asyncio.run(with_session(settings, lambda s: ingest(s, data))))
        return book_ids[-1]

    yield add

    async def remove(session: AsyncSession) -> None:
        await session.execute(delete(Book).where(Book.id.in_(book_ids)))
        await session.commit()

    asyncio.run(with_session(settings, remove))


@contextmanager
def asking_as(client: TestClient, reader: str) -> Iterator[None]:
    """Requests inside come from ``reader``, as they will from whoever is signed in."""
    overrides = client.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_reader] = lambda: reader
    try:
        yield
    finally:
        del overrides[get_reader]


def upload(client: TestClient, data: bytes) -> httpx2.Response:
    return client.post("/v1/books", files={"file": ("book.epub", data, "application/epub+zip")})


def draw(settings: Settings) -> None:
    """Run the render worker until its queue is empty."""

    async def work() -> None:
        engine = db.create_engine(settings.database_url.get_secret_value())
        images = LocalStorage(settings.storage_local_root, Bucket.IMAGES)
        try:
            sessions = db.create_session_factory(engine)
            while await process_one(sessions, build_router(settings), images):
                pass
        finally:
            await engine.dispose()

    asyncio.run(work())


def books(settings: Settings) -> list[Book]:
    async def read(session: AsyncSession) -> list[Book]:
        return list(await session.scalars(select(Book).order_by(Book.created_at)))

    return asyncio.run(with_session(settings, read))


def rows_of(settings: Settings, book_id: str) -> dict[str, int]:
    """How many rows each table still has for a book."""
    tables = ["chapters", "paragraphs", "shingle_indexes", "user_books"]
    tables += ["position_requests", "moments", "events"]

    async def count(session: AsyncSession) -> dict[str, int]:
        counts = {"books": await session.scalar(select(func.count()).where(Book.id == book_id))}
        for table in [*tables, "renders"]:
            query = text(f"SELECT count(*) FROM {table} WHERE book_id = :id")  # noqa: S608
            counts[table] = await session.scalar(query, {"id": book_id})
        return {table: count or 0 for table, count in counts.items()}

    return asyncio.run(with_session(settings, count))


def library_ids(client: TestClient) -> list[str]:
    return [entry["book"]["id"] for entry in client.get("/v1/library").json()["books"]]


def search_ids(client: TestClient, query: str) -> list[str]:
    return [book["id"] for book in client.get("/v1/catalog", params={"q": query}).json()["books"]]


# Importing


def test_an_imported_book_is_the_readers_own_and_in_their_library(
    client: TestClient, settings: Settings, tag: str, tmp_path: Path
) -> None:
    data = book_epub(tag, title=f"{tag} Memoir")
    response = upload(client, data)
    assert response.status_code == 201
    book_id = response.json()["book_id"]
    assert response.json() == {"book_id": book_id, "status": "ready"}

    [book] = [book for book in books(settings) if book.id == book_id]
    assert (book.ownership, book.owner_id) == (Ownership.PRIVATE, LOCAL_READER_ID)
    assert (book.source_site, book.source_url) == (None, None)
    assert stored_files(tmp_path) == [f"private/{epub_key(hashlib.sha256(data).hexdigest())}"]

    assert library_ids(client) == [book_id]
    assert search_ids(client, f"{tag} Memoir") == [book_id]
    assert client.get(f"/v1/books/{book_id}").json()["title"] == f"{tag} Memoir"


def not_an_epub() -> bytes:
    """A zip file, but of something else."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("notes.txt", "Nothing like a book.")
    return buffer.getvalue()


REFUSED = {
    "not a zip file": (lambda tag: b"%PDF-1.7 not a zip file", "not_epub"),
    "a zip of something else": (lambda tag: not_an_epub(), "not_epub"),
    "an empty file": (lambda tag: b"", "not_epub"),
    "over the size limit": (lambda tag: bytes(MAX_UPLOAD_MB * 1024 * 1024 + 1), "too_large"),
    "copy-protected": (
        lambda tag: book_epub(
            tag, extra_files={"META-INF/encryption.xml": encryption_xml({"OEBPS/ch1.xhtml": AES})}
        ),
        "encrypted",
    ),
    "no story found": (
        lambda tag: build_epub([Doc("one.xhtml", "<p>Too short.</p>")], [("1", "one.xhtml")]),
        "unreadable",
    ),
    "no title": (lambda tag: book_epub(tag, title=None), "unreadable"),
}


@pytest.mark.parametrize("case", REFUSED)
def test_a_file_we_cant_use_is_refused_with_its_reason_and_nothing_is_kept(
    client: TestClient, settings: Settings, tag: str, tmp_path: Path, case: str
) -> None:
    make, reason = REFUSED[case]
    before = len(books(settings))
    response = upload(client, make(tag))
    assert response.status_code == 422
    body = response.json()
    assert set(body) == {"reason", "detail"}
    assert body["reason"] == reason
    # One plain sentence: nothing of the parser's report, and nothing of the book.
    assert body["detail"].endswith(".")
    assert len(body["detail"]) < 80
    assert not BOOK_WORD.search(response.text)

    assert len(books(settings)) == before
    assert stored_files(tmp_path) == []
    assert library_ids(client) == []


def test_the_size_limit_holds_whatever_the_client_says_about_the_size(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    """Sent in pieces, an upload has no Content-Length to refuse it by."""
    boundary = "x"
    head = (
        f"--{boundary}\r\n"
        'Content-Disposition: form-data; name="file"; filename="book.epub"\r\n'
        "Content-Type: application/epub+zip\r\n\r\n"
    ).encode()

    def pieces() -> Iterator[bytes]:
        yield head
        for _ in range(MAX_UPLOAD_MB * 16 + 2):
            yield bytes(64 * 1024)
        yield f"\r\n--{boundary}--\r\n".encode()

    response = client.post(
        "/v1/books",
        content=pieces(),
        headers={"content-type": f"multipart/form-data; boundary={boundary}"},
    )
    assert "content-length" not in response.request.headers
    assert (response.status_code, response.json()["reason"]) == (422, "too_large")
    assert stored_files(tmp_path) == []


def test_a_request_without_a_file_is_refused(client: TestClient) -> None:
    for response in (
        client.post("/v1/books", data={"title": "No file here"}),
        client.post("/v1/books", json={"file": "book.epub"}),
    ):
        assert (response.status_code, response.json()["reason"]) == (422, "not_epub")


# The same file again


def test_importing_the_same_file_again_gives_the_book_already_there(
    client: TestClient, settings: Settings, tag: str
) -> None:
    data = book_epub(tag)
    first = upload(client, data)
    again = upload(client, data)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json()
    assert [book.id for book in books(settings) if book.owner_id] == [first.json()["book_id"]]
    assert library_ids(client) == [first.json()["book_id"]]


def test_a_file_thats_on_the_shelf_adds_the_shelf_book_instead_of_a_copy(
    client: TestClient, settings: Settings, tag: str, add_to_shelf: Callable[[bytes], str]
) -> None:
    data = book_epub(tag)
    shelf_id = add_to_shelf(data)
    assert library_ids(client) == []

    response = upload(client, data)
    assert response.status_code == 200
    assert response.json() == {"book_id": shelf_id, "status": "ready"}
    assert library_ids(client) == [shelf_id]
    assert [book.id for book in books(settings) if book.owner_id] == []


def test_two_readers_who_import_the_same_file_each_get_their_own_book(
    client: TestClient, tag: str, tmp_path: Path
) -> None:
    data = book_epub(tag)
    file = f"private/{epub_key(hashlib.sha256(data).hexdigest())}"
    mine = upload(client, data)
    with asking_as(client, OTHER_READER):
        theirs = upload(client, data)
        assert (mine.status_code, theirs.status_code) == (201, 201)
        assert theirs.json()["book_id"] != mine.json()["book_id"]
        assert library_ids(client) == [theirs.json()["book_id"]]
        assert stored_files(tmp_path) == [file]  # one stored file between them

        # Deleting one reader's book leaves the other's whole, file included.
        assert client.delete(f"/v1/books/{theirs.json()['book_id']}").status_code == 204
    assert stored_files(tmp_path) == [file]
    assert client.get(f"/v1/books/{mine.json()['book_id']}").status_code == 200
    assert client.delete(f"/v1/books/{mine.json()['book_id']}").status_code == 204
    assert stored_files(tmp_path) == []


# Who can see it


def opened_offline(book_id: str) -> dict[str, object]:
    """An app event about a book."""
    return {
        "id": str(uuid4()),
        "name": "moment_opened_offline",
        "occurred_at": "2026-12-28T21:15:00Z",
        "props": {"book_id": book_id, "seq": 5},
    }


def everything_about(
    client: TestClient, book_id: str, render_id: str, moment_id: str
) -> dict[str, httpx2.Response]:
    """Every route that takes a book, a render or a Moment. Delete is last."""
    render = {"book_id": book_id, "seq": 5, "style_id": STYLE_ID}
    place = {"input": "chapter", "chapter_id": "c1", "point": "start"}
    activity = {"token": LIVE_ACTIVITY, "render_id": render_id}
    report = {"render_id": render_id, "reason": "spoiler"}
    return {
        "book": client.get(f"/v1/books/{book_id}"),
        "add to library": client.post("/v1/library", json={"book_id": book_id}),
        "progress": client.patch(f"/v1/library/{book_id}", json={"furthest_seq": 3}),
        "locate": client.post(f"/v1/books/{book_id}/locate", json=place),
        "render": client.post("/v1/renders", json=render),
        "get render": client.get(f"/v1/renders/{render_id}"),
        "regenerate": client.post(f"/v1/renders/{render_id}/regenerate"),
        "live activity": client.post("/v1/live-activity-tokens", json=activity),
        "report": client.post("/v1/reports", json=report),
        "event": client.post("/v1/events", json=opened_offline(book_id)),
        "moments": client.get(f"/v1/books/{book_id}/moments"),
        "change moment": client.patch(f"/v1/moments/{moment_id}", json={"favorite": True}),
        "delete": client.delete(f"/v1/books/{book_id}"),
    }


def test_another_readers_book_is_a_404_everywhere_like_one_that_doesnt_exist(
    client: TestClient, settings: Settings, tag: str
) -> None:
    title = f"{tag} Diary"
    with asking_as(client, OTHER_READER):
        book_id = upload(client, book_epub(tag, title=title)).json()["book_id"]
        render = client.post(
            "/v1/renders", json={"book_id": book_id, "seq": 5, "style_id": STYLE_ID}
        )
        render_id = render.json()["render_id"]
    draw(settings)
    with asking_as(client, OTHER_READER):
        [moment] = client.get(f"/v1/books/{book_id}/moments").json()["moments"]

    # The built-in reader asks about a book that isn't theirs.
    assert search_ids(client, title) == []
    assert library_ids(client) == []
    refused = everything_about(client, book_id, render_id, moment["id"])
    missing = everything_about(client, "bk_nosuchbook", "rn_nosuchone", "mo_nosuchone")
    for route, response in refused.items():
        assert response.status_code == 404, route
        assert response.json() == missing[route].json(), route
        assert not BOOK_WORD.search(response.text), route
    assert library_ids(client) == []

    # Its owner asks the same, so those were requests that work, and none of them changed a thing.
    with asking_as(client, OTHER_READER):
        assert search_ids(client, title) == [book_id]
        assert library_ids(client) == [book_id]
        allowed = everything_about(client, book_id, render_id, moment["id"])
        assert {route: response.status_code for route, response in allowed.items()} == {
            "book": 200,
            "add to library": 200,
            "progress": 200,
            "locate": 200,
            "render": 200,
            "get render": 200,
            "regenerate": 202,
            "live activity": 204,
            "report": 204,
            "event": 204,
            "moments": 200,
            "change moment": 200,
            "delete": 204,
        }


# Deleting


def test_deleting_an_import_removes_everything_made_from_it(
    client: TestClient, app: FastAPI, settings: Settings, tag: str, tmp_path: Path
) -> None:
    book_id = upload(client, book_epub(tag)).json()["book_id"]
    phrase = " ".join(f"{tag}2p3w{i}" for i in range(8))
    located = client.post(f"/v1/books/{book_id}/locate", json={"input": "phrase", "text": phrase})
    assert located.json()["confidence"] == "high"
    render = client.post("/v1/renders", json={"book_id": book_id, "seq": 5, "style_id": STYLE_ID})
    draw(settings)
    render_id = render.json()["render_id"]
    report = {"render_id": render_id, "reason": "wrong_moment"}
    assert client.post("/v1/reports", json=report).status_code == 204
    assert client.post("/v1/events", json=opened_offline(book_id)).status_code == 204
    image_url = client.get(f"/v1/renders/{render_id}").json()["image_url"]
    image_path = image_url.removeprefix(settings.image_base_url.rstrip("/"))

    assert rows_of(settings, book_id) == {
        "books": 1,
        "chapters": 3,
        "paragraphs": 30,
        "shingle_indexes": 1,
        "user_books": 1,
        "position_requests": 1,
        "moments": 1,
        "events": 1,
        "renders": 1,
    }
    assert len(stored_files(tmp_path)) == 2  # the EPUB and the image
    assert client.get(f"/img{image_path}").status_code == 200
    assert app.state.matcher.loaded == (book_id,)

    assert client.delete(f"/v1/books/{book_id}").status_code == 204

    assert set(rows_of(settings, book_id).values()) == {0}
    assert stored_files(tmp_path) == []
    assert app.state.matcher.loaded == ()
    assert library_ids(client) == []
    assert client.get(f"/v1/books/{book_id}").status_code == 404
    assert client.get(f"/v1/renders/{render_id}").status_code == 404
    assert client.get(f"/img{image_path}").status_code == 404
    assert client.delete(f"/v1/books/{book_id}").status_code == 404


def test_two_readers_of_a_shelf_book_each_have_their_own_moments(
    client: TestClient, settings: Settings, tag: str, add_to_shelf: Callable[[bytes], str]
) -> None:
    book_id = add_to_shelf(book_epub(tag))
    asked = {"book_id": book_id, "seq": 5, "style_id": STYLE_ID}
    mine = client.post("/v1/renders", json=asked).json()["render_id"]
    draw(settings)
    url = f"/v1/books/{book_id}/moments"
    [moment] = client.get(url).json()["moments"]
    client.patch(f"/v1/moments/{moment['id']}", json={"favorite": True})

    with asking_as(client, OTHER_READER):
        assert client.get(url).json() == {"moments": []}
        # The same image, already drawn: theirs from when they asked for it.
        assert client.post("/v1/renders", json=asked).json()["render_id"] == mine
        [theirs] = client.get(url).json()["moments"]
        refused = client.patch(f"/v1/moments/{moment['id']}", json={"favorite": False})
    assert refused.status_code == 404
    assert (theirs["shown_render_id"], theirs["favorite"]) == (mine, False)
    assert theirs["id"] != moment["id"]
    assert theirs["images"][0]["drawn_at"] > moment["images"][0]["drawn_at"]
    assert client.get(url).json()["moments"][0]["favorite"] is True


def test_a_shelf_book_cant_be_deleted(
    client: TestClient, settings: Settings, tag: str, add_to_shelf: Callable[[bytes], str]
) -> None:
    shelf_id = add_to_shelf(book_epub(tag))
    assert client.post("/v1/library", json={"book_id": shelf_id}).status_code == 201

    assert client.delete(f"/v1/books/{shelf_id}").status_code == 404
    assert rows_of(settings, shelf_id)["books"] == 1
    assert library_ids(client) == [shelf_id]
