"""Object storage behind one interface (PRODUCT.md §12): ``local`` now, ``gcs`` after the move.

Callers name objects by key (``epubs/<sha256>.epub``). The database stores those keys, never a
host path, so moving to a bucket is a copy plus a settings change.
"""

from adapters.storage.factory import build_storage
from adapters.storage.keys import InvalidKeyError, validate_key
from adapters.storage.local import LocalStorage
from adapters.storage.protocol import Bucket, ObjectNotFoundError, Storage

__all__ = [
    "Bucket",
    "InvalidKeyError",
    "LocalStorage",
    "ObjectNotFoundError",
    "Storage",
    "build_storage",
    "validate_key",
]
