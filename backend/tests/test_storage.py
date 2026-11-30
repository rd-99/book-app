import os
import stat
from pathlib import Path

import pytest

from adapters.storage import (
    Bucket,
    InvalidKeyError,
    LocalStorage,
    ObjectNotFoundError,
    build_storage,
    validate_key,
)
from app.settings import Environment, Settings
from tests.helpers import stored_files

pytestmark = pytest.mark.anyio


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path, Bucket.PRIVATE)


async def test_round_trip(storage: LocalStorage) -> None:
    assert not await storage.exists("epubs/abc.epub")
    await storage.put("epubs/abc.epub", b"one", content_type="application/epub+zip")
    assert await storage.exists("epubs/abc.epub")
    assert await storage.get("epubs/abc.epub") == b"one"
    await storage.put("epubs/abc.epub", b"two", content_type="application/epub+zip")
    assert await storage.get("epubs/abc.epub") == b"two"
    await storage.delete("epubs/abc.epub")
    assert not await storage.exists("epubs/abc.epub")


async def test_missing_objects(storage: LocalStorage) -> None:
    with pytest.raises(ObjectNotFoundError):
        await storage.get("nope.bin")
    await storage.delete("nope.bin")  # not an error


async def test_objects_live_under_their_bucket_and_are_private(tmp_path: Path) -> None:
    private = LocalStorage(tmp_path, Bucket.PRIVATE)
    images = LocalStorage(tmp_path, Bucket.IMAGES)
    await private.put("x/1.bin", b"p", content_type="application/octet-stream")
    assert not await images.exists("x/1.bin")
    path = tmp_path / "private" / "x" / "1.bin"
    assert path.read_bytes() == b"p"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.parametrize(
    "key",
    [
        "",
        "/etc/passwd",
        "../x",
        "a/../b",
        "a/./b",
        "a//b",
        "a/",
        ".hidden",
        "A.epub",
        "a\\b",
        "a b",
        "x" * 513,
    ],
)
async def test_invalid_keys_are_rejected(storage: LocalStorage, tmp_path: Path, key: str) -> None:
    with pytest.raises(InvalidKeyError):
        await storage.put(key, b"x", content_type="text/plain")
    with pytest.raises(InvalidKeyError):
        await storage.get(key)
    assert stored_files(tmp_path) == []


def test_valid_keys() -> None:
    for key in ["a", "epubs/0f.epub", "img/ab_cd-ef.webp", "x" * 512]:
        assert validate_key(key) == key


async def test_a_failed_write_leaves_nothing(
    storage: LocalStorage, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    await storage.put("keep.bin", b"old", content_type="application/octet-stream")

    def broken_fsync(fd: int) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "fsync", broken_fsync)
    with pytest.raises(OSError, match="disk full"):
        await storage.put("keep.bin", b"new", content_type="application/octet-stream")
    assert await storage.get("keep.bin") == b"old"
    assert stored_files(tmp_path) == ["private/keep.bin"]


def test_build_storage_uses_the_settings_root(tmp_path: Path) -> None:
    settings = Settings(env=Environment.TEST, storage_local_root=tmp_path)
    storage = build_storage(settings, Bucket.IMAGES)
    assert isinstance(storage, LocalStorage)
    assert storage.bucket is Bucket.IMAGES
