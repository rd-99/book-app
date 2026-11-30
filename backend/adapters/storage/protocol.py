"""The storage interface shared by every backend."""

from enum import StrEnum
from typing import Protocol


class Bucket(StrEnum):
    PRIVATE = "private"  # original EPUBs and extraction artifacts; never served
    IMAGES = "images"  # renders and reference sheets, served through the CDN at their keys


class ObjectNotFoundError(KeyError):
    """No object is stored at this key."""


class Storage(Protocol):
    """One bucket. Keys are relative, ``/``-separated names (see ``validate_key``)."""

    @property
    def bucket(self) -> Bucket: ...

    async def put(self, key: str, data: bytes, *, content_type: str) -> None:
        """Store ``data`` at ``key``, replacing any object there. Readers see all of it or none."""
        ...

    async def get(self, key: str) -> bytes:
        """The object's bytes. Raises ``ObjectNotFoundError``."""
        ...

    async def exists(self, key: str) -> bool: ...

    async def delete(self, key: str) -> None:
        """Remove the object. Deleting a missing key is not an error."""
        ...
