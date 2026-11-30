"""Storage on a local directory: ``<root>/<bucket>/<key>``."""

import asyncio
import contextlib
import os
import tempfile
from pathlib import Path

from adapters.storage.keys import validate_key
from adapters.storage.protocol import Bucket, ObjectNotFoundError


class LocalStorage:
    def __init__(self, root: Path, bucket: Bucket) -> None:
        self._bucket = bucket
        self._dir = (root / bucket.value).resolve()

    @property
    def bucket(self) -> Bucket:
        return self._bucket

    def _path(self, key: str) -> Path:
        return self._dir / validate_key(key)

    async def put(self, key: str, data: bytes, *, content_type: str) -> None:
        # content_type matters to buckets and the CDN; a file on disk doesn't keep it.
        await asyncio.to_thread(self._write, self._path(key), data)

    async def get(self, key: str) -> bytes:
        path = self._path(key)
        try:
            return await asyncio.to_thread(path.read_bytes)
        except FileNotFoundError:
            raise ObjectNotFoundError(key) from None

    async def exists(self, key: str) -> bool:
        return await asyncio.to_thread(self._path(key).is_file)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._path(key).unlink, missing_ok=True)

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        """Write a temp file next to the target, then rename it over: never a partial object."""
        path.parent.mkdir(parents=True, exist_ok=True)
        # mkstemp creates the file readable by this user only (0600).
        handle, temp_name = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        temp = Path(temp_name)
        try:
            with os.fdopen(handle, "wb") as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            temp.replace(path)
        except BaseException:
            with contextlib.suppress(FileNotFoundError):
                temp.unlink()
            raise
