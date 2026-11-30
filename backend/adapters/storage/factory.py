"""Builds a bucket's storage from settings."""

from adapters.storage.local import LocalStorage
from adapters.storage.protocol import Bucket, Storage
from app.settings import Settings, StorageBackend


def build_storage(settings: Settings, bucket: Bucket) -> Storage:
    match settings.storage_backend:
        case StorageBackend.LOCAL:
            return LocalStorage(settings.storage_local_root, bucket)
