"""The render API end to end on fakes (PRODUCT.md §12 "API surface", "Real-time flow"):
``POST /v1/renders`` → worker → ``GET /v1/renders/{id}`` → the image URL serves the image.

The API commits for real, so each test adds its own book and deletes it afterwards.
"""

import asyncio
import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

import db
from adapters import build_router
from adapters.fake.image import SCENE_PATH
from adapters.push import FakePushSender, PushType
from adapters.storage import Bucket, LocalStorage
from app.main import create_app
from app.routers.renders import RenderOut
from app.settings import Environment, Settings
from db import (
    LOCAL_READER_ID,
    Event,
    EventName,
    LiveActivityToken,
    Paragraph,
    PushToken,
    Render,
    RenderWaiter,
    Report,
    ReportReason,
)
from pipeline.push import RenderPushes
from tests.render_helpers import OTHER_STYLE_ID, STYLE_ID, add_book, delete_books
from workers.render_worker import process_one

IMAGE_BASE_URL = "http://testserver/img"
# Synthetic book words look like "apia0p3w12": any of them in a response is leaked book text.
BOOK_WORD = re.compile(r"\b\w+p\d+w\d+\b")


@pytest.fixture
def settings(database_url: str, tmp_path: Path) -> Settings:
    return Settings(
        env=Environment.TEST,
        database_url=database_url,
        storage_local_root=tmp_path,
        image_base_url=IMAGE_BASE_URL,
    )


@pytest.fixture
def book_id(settings: Settings, request: pytest.FixtureRequest) -> Iterator[str]:
    tag = "api" + re.sub(r"[^a-z]", "", request.node.name.lower())[-12:]
    book_id = asyncio.run(_add(settings, tag))
    yield book_id
    asyncio.run(_delete(settings, book_id))


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


async def _add(settings: Settings, tag: str) -> str:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            return await add_book(
                session, LocalStorage(settings.storage_local_root, Bucket.PRIVATE), tag
            )
    finally:
        await engine.dispose()


async def _delete(settings: Settings, book_id: str) -> None:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        await delete_books(engine, [book_id])
    finally:
        await engine.dispose()


async def _work(settings: Settings, sender: FakePushSender | None = None) -> int:
    """Run the worker until the queue is empty. Returns how many renders it processed."""
    engine = db.create_engine(settings.database_url.get_secret_value())
    sessions = db.create_session_factory(engine)
    images = LocalStorage(settings.storage_local_root, Bucket.IMAGES)
    pushes = RenderPushes(sessions, sender) if sender else None
    processed = 0
    try:
        while await process_one(sessions, build_router(settings), images, pushes=pushes):
            processed += 1
    finally:
        await engine.dispose()
    return processed


async def _server_side(settings: Settings, render_id: str) -> tuple[str | None, list[str]]:
    """The render's image prompt and its book's paragraphs: what must never reach a client."""
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            render = await session.get(Render, render_id)
            assert render is not None
            texts = await session.scalars(
                select(Paragraph.text).where(Paragraph.book_id == render.book_id)
            )
            return render.image_prompt, list(texts)
    finally:
        await engine.dispose()


def post(client: TestClient, book_id: str, seq: int = 15, **extra: object) -> httpx2.Response:
    return client.post(
        "/v1/renders", json={"book_id": book_id, "seq": seq, "style_id": STYLE_ID, **extra}
    )


def test_a_render_goes_from_queued_to_an_image(
    client: TestClient, settings: Settings, book_id: str
) -> None:
    created = post(client, book_id)
    assert created.status_code == 202
    body = created.json()
    assert body["status"] == "queued"
    assert body["image_url"] is None
    assert (body["book_id"], body["seq"], body["style_id"], body["variant"]) == (
        book_id,
        15,
        STYLE_ID,
        0,
    )

    assert asyncio.run(_work(settings)) == 1

    done = client.get(f"/v1/renders/{body['render_id']}")
    assert done.status_code == 200
    assert done.json()["status"] == "done"
    image_url = done.json()["image_url"]
    assert re.fullmatch(rf"{IMAGE_BASE_URL}/renders/[0-9a-f]{{64}}\.png", image_url)

    image = client.get(image_url.removeprefix("http://testserver"))
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    assert "immutable" in image.headers["cache-control"]
    assert image.content == SCENE_PATH.read_bytes()


def test_the_same_request_again_is_a_cache_hit(
    client: TestClient, settings: Settings, book_id: str
) -> None:
    first = post(client, book_id, tweak="Make it  NIGHT").json()
    queued_again = post(client, book_id, tweak="make it night")
    assert queued_again.status_code == 202  # still in the queue: the same render, not a new one
    assert queued_again.json()["render_id"] == first["render_id"]

    assert asyncio.run(_work(settings)) == 1
    hit = post(client, book_id, tweak=" make it night ")
    assert hit.status_code == 200
    assert hit.json()["render_id"] == first["render_id"]
    assert hit.json()["status"] == "done"
    assert hit.json()["tweak"] == "make it night"
    assert asyncio.run(_work(settings)) == 0  # nothing new to draw


def test_a_different_style_is_a_different_render(client: TestClient, book_id: str) -> None:
    first = post(client, book_id).json()
    other = client.post(
        "/v1/renders", json={"book_id": book_id, "seq": 15, "style_id": OTHER_STYLE_ID}
    ).json()
    assert other["render_id"] != first["render_id"]


def test_regenerate_adds_the_next_variant(
    client: TestClient, settings: Settings, book_id: str
) -> None:
    first = post(client, book_id).json()
    asyncio.run(_work(settings))
    regenerated = client.post(f"/v1/renders/{first['render_id']}/regenerate")
    assert regenerated.status_code == 202
    assert regenerated.json()["variant"] == 1
    assert regenerated.json()["render_id"] != first["render_id"]

    asyncio.run(_work(settings))
    done = client.get(f"/v1/renders/{regenerated.json()['render_id']}").json()
    assert done["status"] == "done"
    first_done = client.get(f"/v1/renders/{first['render_id']}").json()
    assert done["image_url"] != first_done["image_url"]  # each variant has its own image


def test_unknown_things_are_404(client: TestClient, book_id: str) -> None:
    unknown_book = client.post(
        "/v1/renders", json={"book_id": "bk_nope", "seq": 1, "style_id": STYLE_ID}
    )
    assert (unknown_book.status_code, unknown_book.json()) == (404, {"detail": "book not found"})
    unknown_style = client.post(
        "/v1/renders", json={"book_id": book_id, "seq": 1, "style_id": "st_nope"}
    )
    assert (unknown_style.status_code, unknown_style.json()) == (404, {"detail": "style not found"})
    assert client.get("/v1/renders/rn_nope").status_code == 404
    assert client.post("/v1/renders/rn_nope/regenerate").status_code == 404


@pytest.mark.parametrize("seq", [0, -1, 21, 10_000])
def test_positions_outside_the_book_are_422(client: TestClient, book_id: str, seq: int) -> None:
    response = post(client, book_id, seq=seq)
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "seq"]


def test_bad_bodies_are_422(client: TestClient, book_id: str) -> None:
    assert post(client, book_id, tweak="x" * 201).status_code == 422
    assert post(client, book_id, prompt="draw anything").status_code == 422  # no extra fields


def test_responses_never_carry_the_prompt_or_book_text(
    client: TestClient, settings: Settings, book_id: str
) -> None:
    created = post(client, book_id, tweak="rain")
    render_id = created.json()["render_id"]
    asyncio.run(_work(settings))
    responses = [
        created,
        post(client, book_id, tweak="rain"),
        client.get(f"/v1/renders/{render_id}"),
        client.post(f"/v1/renders/{render_id}/regenerate"),
    ]
    image_prompt, paragraphs = asyncio.run(_server_side(settings, render_id))
    assert image_prompt
    assert paragraphs

    for response in responses:
        assert set(response.json()) == set(RenderOut.model_fields)
        text = response.text
        assert image_prompt not in text
        assert not BOOK_WORD.search(text)
        assert not any(paragraph in text for paragraph in paragraphs)


@pytest.mark.parametrize(
    "path",
    [
        "/img/renders/" + "0" * 64 + ".png",  # not stored
        "/img/epubs/" + "0" * 64 + ".epub",  # outside renders/
        "/img/renders/../epubs/x.png",
        "/img/renders/" + "0" * 64 + ".txt",
        "/img/renders",
    ],
)
def test_only_stored_render_images_are_served(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


# Moments (PRODUCT.md §11 "Screens", §12 "API surface").


def moments(client: TestClient, book_id: str) -> list[dict[str, Any]]:
    response = client.get(f"/v1/books/{book_id}/moments")
    assert response.status_code == 200
    assert not BOOK_WORD.search(response.text)
    return response.json()["moments"]


def test_a_readers_images_are_kept_as_moments_in_story_order(
    client: TestClient, settings: Settings, book_id: str
) -> None:
    late = post(client, book_id, seq=15).json()["render_id"]
    assert moments(client, book_id) == []  # nothing to show until an image is done
    asyncio.run(_work(settings))
    early = post(client, book_id, seq=3).json()["render_id"]
    asyncio.run(_work(settings))
    tweaked = post(client, book_id, seq=15, tweak="Make it  night").json()["render_id"]
    asyncio.run(_work(settings))
    again = client.post(f"/v1/renders/{late}/regenerate").json()["render_id"]
    asyncio.run(_work(settings))
    post(client, book_id, seq=15)  # an image they already have
    post(client, book_id, seq=15, tweak="add rain")  # still in the queue

    first, second = moments(client, book_id)
    assert (first["seq"], second["seq"]) == (3, 15)
    assert [moment["chapter"] for moment in (first, second)] == [
        {"id": "c1", "order": 1, "title": "Chapter 1"},
        {"id": "c2", "order": 2, "title": "Chapter 2"},
    ]
    assert (second["label"], second["page"]) == ("Chapter 2 · 50% in", None)
    assert [image["render_id"] for image in first["images"]] == [early]
    assert [
        (image["render_id"], image["tweak"], image["variant"]) for image in second["images"]
    ] == [(late, None, 0), (tweaked, "make it night", 0), (again, None, 1)]
    for image in [*first["images"], *second["images"]]:
        render = client.get(f"/v1/renders/{image['render_id']}").json()
        assert image["image_url"] == render["image_url"]
    assert (second["shown_render_id"], second["favorite"]) == (late, False)

    prompt, paragraphs = asyncio.run(_server_side(settings, late))
    body = client.get(f"/v1/books/{book_id}/moments").text
    assert prompt
    assert prompt not in body
    assert not any(paragraph in body for paragraph in paragraphs)


def test_a_reader_changes_a_moment(client: TestClient, settings: Settings, book_id: str) -> None:
    first = post(client, book_id).json()["render_id"]
    second = post(client, book_id, tweak="make it night").json()["render_id"]
    elsewhere = post(client, book_id, seq=3).json()["render_id"]
    asyncio.run(_work(settings))
    queued = post(client, book_id, tweak="add rain").json()["render_id"]
    [_, moment] = moments(client, book_id)
    url = f"/v1/moments/{moment['id']}"

    liked = client.patch(url, json={"favorite": True})
    assert (liked.status_code, liked.json()) == (200, moment | {"favorite": True})
    chosen = client.patch(url, json={"shown_render_id": second})
    assert chosen.json() == moment | {"favorite": True, "shown_render_id": second}
    assert moments(client, book_id)[1] == chosen.json()

    for refused in (elsewhere, queued, "rn_nope"):
        response = client.patch(url, json={"favorite": False, "shown_render_id": refused})
        assert response.status_code == 422, refused
        assert response.json()["detail"][0]["loc"] == ["body", "shown_render_id"]
    assert client.patch(url, json={}).status_code == 422
    assert moments(client, book_id)[1] == chosen.json()  # a refusal changes nothing

    both = client.patch(url, json={"favorite": False, "shown_render_id": first})
    assert both.json() == moment


def test_a_moment_thats_not_there_is_a_404(client: TestClient) -> None:
    unknown = client.patch("/v1/moments/mo_nope", json={"favorite": True})
    assert (unknown.status_code, unknown.json()) == (404, {"detail": "moment not found"})
    assert client.get("/v1/books/bk_nope/moments").status_code == 404


# Reports that an image looks wrong (PRODUCT.md §13 "Report reasons").


async def _reports(settings: Settings, render_id: str) -> set[tuple[str, str]]:
    """Who reported this render, and why."""
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            rows = await session.scalars(select(Report).where(Report.render_id == render_id))
            return {(row.user_id, row.reason.value) for row in rows.all()}
    finally:
        await engine.dispose()


def test_each_reason_is_stored_once(client: TestClient, settings: Settings, book_id: str) -> None:
    render_id = post(client, book_id).json()["render_id"]
    reasons = ["wrong_moment", "character_looks_wrong", "spoiler", "something_else"]
    assert [reason.value for reason in ReportReason] == reasons
    for reason in [*reasons, "spoiler"]:  # the app may send one again if the answer was lost
        sent = client.post("/v1/reports", json={"render_id": render_id, "reason": reason})
        assert (sent.status_code, sent.content) == (204, b"")
    assert asyncio.run(_reports(settings, render_id)) == {
        (LOCAL_READER_ID, reason) for reason in reasons
    }


def test_a_report_that_makes_no_sense_isnt_stored(
    client: TestClient, settings: Settings, book_id: str
) -> None:
    unknown = client.post("/v1/reports", json={"render_id": "rn_nope", "reason": "spoiler"})
    assert (unknown.status_code, unknown.json()) == (404, {"detail": "render not found"})

    render_id = post(client, book_id).json()["render_id"]
    for body in ({"reason": "ugly"}, {}, {"reason": "spoiler", "note": "it gave away the end"}):
        refused = client.post("/v1/reports", json={"render_id": render_id, **body})
        assert refused.status_code == 422, body
    assert asyncio.run(_reports(settings, render_id)) == set()


# Things only the app can see (PRODUCT.md §12 "API surface": Events, §13 "Metrics").

EVENT_ID = "7d3f1c52-9a0e-4b6d-8c1f-2e5a90b7d364"
OPENED_AT = datetime(2026, 12, 28, 21, 15, tzinfo=UTC)


def opened_offline(book_id: str, **changes: object) -> dict[str, object]:
    return {
        "id": EVENT_ID,
        "name": "moment_opened_offline",
        "occurred_at": "2026-12-28T21:15:00Z",
        "props": {"book_id": book_id, "seq": 15},
        **changes,
    }


async def _events(settings: Settings, book_id: str) -> list[Event]:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            rows = await session.scalars(select(Event).where(Event.book_id == book_id))
            return list(rows)
    finally:
        await engine.dispose()


def test_an_event_is_stored_once_with_when_it_happened(
    client: TestClient, settings: Settings, book_id: str
) -> None:
    assert [name.value for name in EventName] == ["moment_opened_offline"]
    # The app sends one again if the answer was lost. Swift writes its UUIDs in capitals.
    for event_id in (EVENT_ID, EVENT_ID, EVENT_ID.upper()):
        sent = client.post("/v1/events", json=opened_offline(book_id, id=event_id))
        assert (sent.status_code, sent.content) == (204, b"")

    [event] = asyncio.run(_events(settings, book_id))
    assert (event.user_id, event.name) == (LOCAL_READER_ID, EventName.MOMENT_OPENED_OFFLINE)
    assert (event.book_id, event.seq) == (book_id, 15)
    assert event.occurred_at == OPENED_AT
    assert datetime.now(UTC) - event.received_at < timedelta(minutes=5)  # when it arrived

    # Opening the same Moment again is another event, even at the same time.
    again = opened_offline(book_id, id=str(uuid4()))
    assert client.post("/v1/events", json=again).status_code == 204
    assert len(asyncio.run(_events(settings, book_id))) == 2


def test_an_event_that_makes_no_sense_isnt_stored(
    client: TestClient, settings: Settings, book_id: str
) -> None:
    unknown = client.post("/v1/events", json=opened_offline("bk_nope"))
    assert (unknown.status_code, unknown.json()) == (404, {"detail": "book not found"})

    place = {"book_id": book_id, "seq": 15}
    refused: list[dict[str, object]] = [
        {"name": "moment_opened"},
        {"name": None},
        {"id": "first"},
        {"occurred_at": "2026-12-28T21:15:00"},  # no time zone
        {"occurred_at": "0001-01-01T00:00:00+14:00"},  # no such time in UTC
        {"note": "it was lovely"},
        {"props": {}},
        {"props": {"book_id": book_id}},
        {"props": {**place, "seq": 0}},
        {"props": {**place, "seq": "15"}},
        {"props": {**place, "seq": 9_999}},  # past the end of the book
        {"props": {**place, "seq": 2**40}},
        {"props": {**place, "book_id": "Dracula, chapter 3"}},
        {"props": {**place, "note": "it was lovely"}},
    ]
    for changes in refused:
        response = client.post("/v1/events", json=opened_offline(book_id, **changes))
        assert response.status_code == 422, changes
    for field in ("id", "name", "occurred_at", "props"):
        body = opened_offline(book_id)
        del body[field]
        assert client.post("/v1/events", json=body).status_code == 422, field
    assert asyncio.run(_events(settings, book_id)) == []


# Pushes to the reader's phone (PRODUCT.md §12 "Real-time flow on the server", step 4).

PHONE = "a1" * 32
LIVE_ACTIVITY = "b2" * 80


async def _push_rows(settings: Settings) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """Phones by token, Live Activities by token, and the renders someone is waiting for."""
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            phones = await session.scalars(select(PushToken))
            activities = await session.scalars(select(LiveActivityToken))
            waiting = await session.scalars(select(RenderWaiter.render_id))
            return (
                {phone.token: phone.user_id for phone in phones},
                {activity.token: activity.render_id for activity in activities},
                list(waiting),
            )
    finally:
        await engine.dispose()


async def _forget_phones(settings: Settings) -> None:
    engine = db.create_engine(settings.database_url.get_secret_value())
    try:
        async with engine.begin() as connection:
            await connection.execute(delete(PushToken))
    finally:
        await engine.dispose()


@pytest.fixture
def phone(client: TestClient, settings: Settings) -> Iterator[str]:
    """The reader's phone, which has sent its token."""
    assert client.post("/v1/push-tokens", json={"token": PHONE}).status_code == 204
    yield PHONE
    asyncio.run(_forget_phones(settings))


def test_tokens_are_stored(
    client: TestClient, settings: Settings, book_id: str, phone: str
) -> None:
    render_id = post(client, book_id).json()["render_id"]
    body = {"token": LIVE_ACTIVITY, "render_id": render_id}
    for _ in range(2):  # sending one again changes nothing
        assert client.post("/v1/push-tokens", json={"token": phone}).status_code == 204
        assert client.post("/v1/live-activity-tokens", json=body).status_code == 204
    assert asyncio.run(_push_rows(settings)) == (
        {phone: LOCAL_READER_ID},
        {LIVE_ACTIVITY: render_id},
        [render_id],
    )

    unknown = client.post("/v1/live-activity-tokens", json=body | {"render_id": "rn_nope"})
    assert unknown.status_code == 404


def test_each_step_updates_the_live_activity_once(
    client: TestClient, settings: Settings, book_id: str
) -> None:
    render_id = post(client, book_id).json()["render_id"]
    client.post("/v1/live-activity-tokens", json={"token": LIVE_ACTIVITY, "render_id": render_id})
    sender = FakePushSender()
    asyncio.run(_work(settings, sender))

    assert {(push.type, push.token) for push in sender.sent} == {
        (PushType.LIVE_ACTIVITY, LIVE_ACTIVITY)
    }
    updates = [push.payload["aps"] for push in sender.sent]
    assert [(aps["event"], aps["content-state"]) for aps in updates] == [
        ("update", {"step": "reading"}),
        ("update", {"step": "drawing"}),
        ("end", {"step": "ready"}),
    ]
    assert asyncio.run(_push_rows(settings)) == ({}, {}, [])


def test_the_ready_notification_is_sent_once(
    client: TestClient, settings: Settings, book_id: str, phone: str
) -> None:
    render_id = post(client, book_id).json()["render_id"]
    sender = FakePushSender()
    asyncio.run(_work(settings, sender))
    assert post(client, book_id).status_code == 200  # drawn already: nothing to wait for
    asyncio.run(_work(settings, sender))

    [push] = sender.sent
    assert (push.type, push.token, push.collapse_id) == (PushType.ALERT, phone, render_id)
    assert push.payload == {
        "aps": {
            "alert": {
                "title": "Your image is ready",
                "body": "A Test Book\nChapter 2 \u00b7 50% in",
            },
            "sound": "default",
        },
        "link": f"bookapp://moment?book={book_id}&seq=15&render={render_id}",
    }
    assert not BOOK_WORD.search(json.dumps(push.payload))
