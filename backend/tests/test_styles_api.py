"""Art styles end to end (PRODUCT.md §9 "Styles"; §12 "API surface": Styles): ``/v1/styles``, a
book's own style in the library, and drawing in a style of the reader's own.

The API commits for real, so what a test makes is deleted afterwards. Requests come from the
built-in reader unless a test says another one is asking (``asking_as``).
"""

import asyncio
import hashlib
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

import db
from adapters.storage import Bucket, LocalStorage
from app.main import create_app
from app.settings import Environment, Settings
from db import Book, Ownership, Style, User
from pipeline.styles import publish_previews
from tests.helpers import stored_files
from tests.render_helpers import RecordingLLM, router_for
from tests.test_import_api import OTHER_READER, asking_as, upload
from tests.test_ingest import book_epub
from tests.test_locate_api import with_session
from workers.render_worker import process_one

PRESETS = [
    "st_romance_cover",
    "st_anime",
    "st_watercolor",
    "st_oil_painting",
    "st_cinematic",
    "st_comic_ink",
    "st_dark_fantasy",
    "st_cozy_storybook",
]
SKETCH = {"name": "Charcoal", "description": "Rough charcoal sketch on cream paper"}


@pytest.fixture
def settings(database_url: str, tmp_path: Path) -> Settings:
    return Settings(env=Environment.TEST, database_url=database_url, storage_local_root=tmp_path)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    async def add_reader(session: AsyncSession) -> None:
        session.add(User(id=OTHER_READER))
        await session.commit()

    async def clean_up(session: AsyncSession) -> None:
        # Books first: their renders go with them, and a style in use can't be deleted.
        await session.execute(delete(Book).where(Book.ownership == Ownership.PRIVATE))
        await session.execute(delete(Style).where(Style.owner_id.is_not(None)))
        await session.execute(delete(User).where(User.id == OTHER_READER))
        for preset in await session.scalars(select(Style)):
            preset.preview_keys = []
        await session.commit()

    asyncio.run(with_session(settings, add_reader))
    with TestClient(create_app(settings)) as client:
        yield client
    asyncio.run(with_session(settings, clean_up))


@pytest.fixture
def book_id(client: TestClient, request: pytest.FixtureRequest) -> str:
    """The built-in reader's own book, in their library: seq 1..30."""
    digest = hashlib.sha256(request.node.nodeid.encode()).hexdigest()
    tag = "sty" + "".join(chr(ord("a") + int(char, 16)) for char in digest[:10])
    return upload(client, book_epub(tag)).json()["book_id"]


def create(client: TestClient, **changes: str) -> str:
    response = client.post("/v1/styles", json=SKETCH | changes)
    assert response.status_code == 201
    return response.json()["id"]


def style_ids(client: TestClient) -> list[str]:
    return [style["id"] for style in client.get("/v1/styles").json()["styles"]]


def library_entry(client: TestClient, book_id: str) -> dict[str, object]:
    [entry] = [e for e in client.get("/v1/library").json()["books"] if e["book"]["id"] == book_id]
    return entry


def test_the_presets_are_listed_in_order_without_their_prompts(
    client: TestClient, settings: Settings
) -> None:
    async def read(session: AsyncSession) -> list[str]:
        return list(await session.scalars(select(Style.prompt)))

    response = client.get("/v1/styles")
    assert [style["id"] for style in response.json()["styles"]] == PRESETS
    assert response.json()["styles"][1] == {
        "id": "st_anime",
        "name": "Anime",
        "description": None,
        "previews": [],  # none until they're published
    }
    prompts = asyncio.run(with_session(settings, read))
    assert len(prompts) == len(PRESETS)
    assert not any(prompt in response.text for prompt in prompts)


def test_published_previews_are_served_and_publishing_again_changes_nothing(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    images = LocalStorage(tmp_path, Bucket.IMAGES)

    def publish() -> int:
        return asyncio.run(with_session(settings, lambda s: publish_previews(s, images)))

    assert publish() == len(PRESETS)
    listed = client.get("/v1/styles").json()
    files = stored_files(tmp_path)
    assert len(files) == len(PRESETS)
    for style in listed["styles"]:
        [url] = style["previews"]
        image = client.get("/img" + url.removeprefix(settings.image_base_url.rstrip("/")))
        assert (image.status_code, image.headers["content-type"]) == (200, "image/jpeg")

    assert publish() == len(PRESETS)
    assert client.get("/v1/styles").json() == listed
    assert stored_files(tmp_path) == files


def test_a_readers_own_styles_follow_the_presets_oldest_first(client: TestClient) -> None:
    response = client.post(
        "/v1/styles", json={"name": "  Charcoal ", "description": f" {SKETCH['description']}\n"}
    )
    assert response.status_code == 201
    first = response.json()
    assert first == {"id": first["id"], **SKETCH, "previews": []}
    second = create(client, name="Stained glass")
    assert style_ids(client) == [*PRESETS, first["id"], second]
    assert client.get("/v1/styles").json()["styles"][-2] == first


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", "   "),
        ("name", "n" * 41),
        ("name", "nul \0"),
        ("description", "too short"),
        ("description", " " * 20),
        ("description", "d" * 501),
        ("description", "charcoal \0 sketch"),
    ],
)
def test_a_style_that_isnt_described_properly_is_refused(
    client: TestClient, field: str, value: str
) -> None:
    response = client.post("/v1/styles", json=SKETCH | {field: value})
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]
    assert style_ids(client) == PRESETS


def test_a_book_keeps_its_own_style_until_its_removed(client: TestClient, book_id: str) -> None:
    path = f"/v1/library/{book_id}"
    assert library_entry(client, book_id)["style_id"] is None
    client.patch(path, json={"furthest_seq": 12})

    # The style and the progress are changed one at a time without touching each other.
    own = create(client)
    changed = client.patch(path, json={"style": {"style_id": own}})
    assert (changed.status_code, changed.json()["style_id"]) == (200, own)
    assert changed.json()["furthest_seq"] == 12
    assert client.patch(path, json={"furthest_seq": 5}).json()["style_id"] == own
    assert library_entry(client, book_id)["style_id"] == own

    both = client.patch(path, json={"furthest_seq": 7, "style": {"style_id": "st_anime"}}).json()
    assert (both["furthest_seq"], both["style_id"]) == (7, "st_anime")

    removed = client.patch(path, json={"style": {}}).json()
    assert (removed["furthest_seq"], removed["style_id"]) == (7, None)
    assert library_entry(client, book_id)["style_id"] is None


def test_a_refused_change_to_a_library_book_changes_nothing(
    client: TestClient, book_id: str
) -> None:
    path = f"/v1/library/{book_id}"
    unknown = client.patch(path, json={"furthest_seq": 9, "style": {"style_id": "st_nosuch"}})
    assert (unknown.status_code, unknown.json()["detail"]) == (404, "style not found")
    beyond = client.patch(path, json={"furthest_seq": 31, "style": {"style_id": "st_anime"}})
    assert beyond.status_code == 422
    assert client.patch(path, json={}).status_code == 422
    entry = library_entry(client, book_id)
    assert (entry["furthest_seq"], entry["style_id"]) == (0, None)


def test_a_moment_is_drawn_in_a_style_of_the_readers_own(
    client: TestClient, settings: Settings, book_id: str
) -> None:
    style_id = create(client)
    asked = client.post("/v1/renders", json={"book_id": book_id, "seq": 5, "style_id": style_id})
    assert (asked.status_code, asked.json()["style_id"]) == (202, style_id)

    llm = RecordingLLM()

    async def draw() -> None:
        engine = db.create_engine(settings.database_url.get_secret_value())
        images = LocalStorage(settings.storage_local_root, Bucket.IMAGES)
        try:
            assert await process_one(db.create_session_factory(engine), router_for(llm=llm), images)
        finally:
            await engine.dispose()

    asyncio.run(draw())
    done = client.get(f"/v1/renders/{asked.json()['render_id']}").json()
    assert done["status"] == "done"
    [request] = llm.requests
    assert SKETCH["description"] in str(request)


def test_another_readers_style_is_a_404_everywhere_like_one_that_doesnt_exist(
    client: TestClient, book_id: str
) -> None:
    with asking_as(client, OTHER_READER):
        theirs = create(client, name="Private style")
        assert style_ids(client) == [*PRESETS, theirs]
    assert style_ids(client) == PRESETS
    assert "Private style" not in client.get("/v1/styles").text

    for style_id in (theirs, "st_nosuch"):
        render = {"book_id": book_id, "seq": 5, "style_id": style_id}
        for response in (
            client.post("/v1/renders", json=render),
            client.patch(f"/v1/library/{book_id}", json={"style": {"style_id": style_id}}),
        ):
            assert (response.status_code, response.json()) == (404, {"detail": "style not found"})
    assert library_entry(client, book_id)["style_id"] is None


def test_a_render_in_another_readers_style_is_a_404(
    client: TestClient, settings: Settings, book_id: str
) -> None:
    """Both can see a shelf book, but not each other's styles, so not those renders either."""

    async def move_to_shelf(session: AsyncSession, ownership: Ownership) -> None:
        book = await session.get_one(Book, book_id)
        book.owner_id = None if ownership is Ownership.PUBLIC else "us_local"
        book.ownership = ownership
        await session.commit()

    asyncio.run(with_session(settings, lambda s: move_to_shelf(s, Ownership.PUBLIC)))
    try:
        with asking_as(client, OTHER_READER):
            render = {"book_id": book_id, "seq": 5, "style_id": create(client)}
            render_id = client.post("/v1/renders", json=render).json()["render_id"]
            assert client.get(f"/v1/renders/{render_id}").status_code == 200
        activity = {"token": "b2" * 40, "render_id": render_id}
        for response in (
            client.get(f"/v1/renders/{render_id}"),
            client.post(f"/v1/renders/{render_id}/regenerate"),
            client.post("/v1/live-activity-tokens", json=activity),
        ):
            assert (response.status_code, response.json()) == (404, {"detail": "render not found"})
    finally:  # private again, so the clean-up deletes it
        asyncio.run(with_session(settings, lambda s: move_to_shelf(s, Ownership.PRIVATE)))
