"""``/v1/catalog``, ``/v1/books/{book}`` and ``/v1/library`` end to end (PRODUCT.md §12 "API
surface", §7 "Progress").

The API commits for real, so each test adds its own books and deletes them afterwards; their
library entries go with them. Every request acts as the built-in reader.
"""

import asyncio
import hashlib
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

import db
from adapters.storage import Bucket, LocalStorage
from app.main import create_app
from app.settings import Environment, Settings
from db import Book, BookStatus
from pipeline.ingest import ingest_epub
from tests.render_helpers import delete_books
from tests.test_ingest import book_epub
from tests.test_locate_api import BOOK_WORD, with_session

type AddBook = Callable[..., str]


@pytest.fixture
def settings(database_url: str, tmp_path: Path) -> Settings:
    return Settings(env=Environment.TEST, database_url=database_url, storage_local_root=tmp_path)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def tag(request: pytest.FixtureRequest) -> str:
    """Letters unique to the test, so its books' words, files and titles are its own."""
    digest = hashlib.sha256(request.node.nodeid.encode()).hexdigest()
    return "lib" + "".join(chr(ord("a") + int(char, 16)) for char in digest[:10])


@pytest.fixture
def add_book(settings: Settings, tag: str) -> Iterator[AddBook]:
    """Ingest a three-chapter book (seq 1..30) titled "<tag> <name>". Deleted after the test."""
    book_ids: list[str] = []
    storage = LocalStorage(settings.storage_local_root, Bucket.PRIVATE)

    def add(name: str = "Tale", *, pages: bool = False) -> str:
        data = book_epub(f"{tag}{name.lower()}", title=f"{tag} {name}", pages=pages)

        async def ingest(session: AsyncSession) -> str:
            return (await ingest_epub(data, session=session, storage=storage)).book_id

        book_id = asyncio.run(with_session(settings, ingest))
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


def set_status(settings: Settings, book_id: str, status: BookStatus) -> None:
    async def change(session: AsyncSession) -> None:
        await session.execute(update(Book).where(Book.id == book_id).values(status=status))
        await session.commit()

    asyncio.run(with_session(settings, change))


def add_to_library(client: TestClient, book_id: str) -> httpx2.Response:
    return client.post("/v1/library", json={"book_id": book_id})


def set_progress(client: TestClient, book_id: str, seq: object) -> httpx2.Response:
    return client.patch(f"/v1/library/{book_id}", json={"furthest_seq": seq})


def library_entry(client: TestClient, book_id: str) -> dict[str, object] | None:
    books = client.get("/v1/library").json()["books"]
    return next((entry for entry in books if entry["book"]["id"] == book_id), None)


# Catalog


def test_search_finds_a_ready_book_by_title(
    client: TestClient, add_book: AddBook, tag: str
) -> None:
    book_id = add_book()
    response = client.get("/v1/catalog", params={"q": f"{tag.upper()} tale"})
    assert response.status_code == 200
    assert response.json() == {
        "books": [
            {"id": book_id, "title": f"{tag} Tale", "authors": ["Test Author"], "pages": None}
        ]
    }


def test_a_book_still_processing_never_shows_up_in_search(
    client: TestClient, settings: Settings, add_book: AddBook, tag: str
) -> None:
    book_id = add_book()
    set_status(settings, book_id, BookStatus.PROCESSING)
    assert client.get("/v1/catalog", params={"q": tag}).json() == {"books": []}
    assert client.get(f"/v1/books/{book_id}").status_code == 404
    assert add_to_library(client, book_id).status_code == 404


def test_search_needs_at_least_two_characters(client: TestClient) -> None:
    assert client.get("/v1/catalog", params={"q": "a"}).status_code == 422
    assert client.get("/v1/catalog").status_code == 422


def test_book_details_list_chapters_and_which_edition_pages_match(
    client: TestClient, add_book: AddBook, tag: str
) -> None:
    book_id = add_book("Paged", pages=True)
    response = client.get(f"/v1/books/{book_id}")
    assert response.status_code == 200
    assert response.json() == {
        "id": book_id,
        "title": f"{tag} Paged",
        "authors": ["Test Author"],
        "pages": "Pages match the print edition",
        "word_count": 1200,
        "chapters": [{"id": f"c{i}", "order": i, "title": f"Chapter {i}"} for i in (1, 2, 3)],
    }
    assert client.get("/v1/books/bk_nosuchbook").status_code == 404


# Library and progress


def test_adding_a_book_is_201_then_200_and_starts_not_started(
    client: TestClient, add_book: AddBook
) -> None:
    book_id = add_book()
    first = add_to_library(client, book_id)
    assert first.status_code == 201
    assert (first.json()["furthest_seq"], first.json()["progress_label"]) == (0, "Not started")
    assert add_to_library(client, book_id).status_code == 200
    assert add_to_library(client, "bk_nosuchbook").status_code == 404


def test_progress_can_be_moved_back_with_patch(client: TestClient, add_book: AddBook) -> None:
    book_id = add_book("Paged", pages=True)
    add_to_library(client, book_id)

    forward = set_progress(client, book_id, 25)
    assert forward.status_code == 200
    assert (forward.json()["furthest_seq"], forward.json()["progress_label"]) == (
        25,
        "Chapter 3 · p. 3",
    )
    back = set_progress(client, book_id, 4)
    assert (back.json()["furthest_seq"], back.json()["progress_label"]) == (4, "Chapter 1 · p. 1")

    entry = library_entry(client, book_id)
    assert entry is not None
    assert (entry["furthest_seq"], entry["progress_label"]) == (4, "Chapter 1 · p. 1")


def test_patch_refuses_positions_outside_the_book_and_books_not_in_the_library(
    client: TestClient, add_book: AddBook
) -> None:
    book_id = add_book()
    assert set_progress(client, book_id, 3).status_code == 404  # not added yet
    add_to_library(client, book_id)

    beyond = set_progress(client, book_id, 31)
    assert beyond.status_code == 422
    (error,) = beyond.json()["detail"]
    assert (error["loc"], error["msg"]) == (["body", "furthest_seq"], "not a position in this book")
    assert set_progress(client, book_id, -1).status_code == 422
    assert set_progress(client, book_id, 0).json()["progress_label"] == "Not started"


def test_no_response_contains_book_text(client: TestClient, add_book: AddBook, tag: str) -> None:
    book_id = add_book()
    paged_id = add_book("Paged", pages=True)
    responses = [
        client.get("/v1/catalog", params={"q": tag}),
        client.get(f"/v1/books/{book_id}"),
        client.get(f"/v1/books/{paged_id}"),
        add_to_library(client, book_id),
        add_to_library(client, paged_id),
        set_progress(client, book_id, 17),
        set_progress(client, paged_id, 29),
        client.get("/v1/library"),
    ]
    assert all(response.status_code in {200, 201} for response in responses)
    assert len(client.get("/v1/catalog", params={"q": tag}).json()["books"]) == 2
    for response in responses:
        assert not BOOK_WORD.search(response.text), response.request.url
