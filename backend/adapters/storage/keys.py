"""Object keys: the only way callers (and the database) refer to stored objects."""

import re

MAX_KEY_LENGTH = 512
# Segments start with a letter or digit, so ".", ".." and hidden names can't appear, and keys
# are the same on a case-insensitive disk, a bucket and in a URL.
_KEY = re.compile(r"[a-z0-9][a-z0-9._-]*(?:/[a-z0-9][a-z0-9._-]*)*")


class InvalidKeyError(ValueError):
    """The key isn't a relative, lowercase, ``/``-separated object name."""


def validate_key(key: str) -> str:
    if len(key) > MAX_KEY_LENGTH or not _KEY.fullmatch(key):
        msg = f"invalid object key {key!r}: use lowercase a-z, 0-9, '.', '_', '-' and '/' only"
        raise InvalidKeyError(msg)
    return key
