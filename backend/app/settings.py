"""Runtime configuration.

Every setting comes from an environment variable prefixed with ``BOOKAPP_`` (12-factor), so the
same container runs on the laptop (Docker Compose) and later on Cloud Run unchanged.
"""

from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

if TYPE_CHECKING:
    from pipeline.matcher import MatchThresholds

# The dev Postgres from docker-compose.yml, reached from the host.
LOCAL_DATABASE_URL = "postgresql+asyncpg://bookapp:bookapp@localhost:5432/bookapp"


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class ModelAdapters(StrEnum):
    FAKE = "fake"  # deterministic, offline, $0 (PRODUCT.md §12 "Environments")
    REAL = "real"  # hosted providers; opt-in


class StorageBackend(StrEnum):
    LOCAL = "local"  # a directory on this machine (the laptop during the MVP test, §12)


class PushSenderKind(StrEnum):
    FAKE = "fake"  # logs each push and reaches no phone. APNs comes with the push key.


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BOOKAPP_", frozen=True, extra="ignore")

    env: Environment = Environment.LOCAL
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Secret, so it never shows up in logs or reprs. Use .get_secret_value() to read it.
    database_url: SecretStr = SecretStr(LOCAL_DATABASE_URL)
    model_adapters: ModelAdapters = ModelAdapters.FAKE
    # Recorded fake-LLM fixtures (book-derived, so kept outside the repo), searched first.
    fake_fixtures_dir: Path | None = None
    # Per model call; past it the router falls back (PRODUCT.md §10).
    model_timeout_s: float = Field(default=30.0, gt=0)
    # Object storage (PRODUCT.md §12). The database stores object keys, never these paths.
    storage_backend: StorageBackend = StorageBackend.LOCAL
    # Root of the local backend; each bucket is a folder under it. Relative paths are resolved
    # against the working directory, so deployed envs must set an absolute one.
    storage_local_root: Path = Path(".data/storage")
    # Image URLs are this base plus the image's key. Locally the API serves the images bucket at
    # /img; later a CDN in front of the bucket takes over (PRODUCT.md §12 "Data stores").
    image_base_url: str = "http://localhost:8000/img"

    # Real models, through OpenRouter (PRODUCT.md §10). Read only when model_adapters is real.
    # The key is secret, so it never shows up in logs or reprs; set it in the environment only.
    openrouter_api_key: SecretStr | None = None
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    # OpenRouter model ids. Candidates, not final picks: the bake-off chooses (§10).
    prompt_model: str = "google/gemini-3.8-flash"
    image_model: str = "google/gemini-nano-banana-3"
    image_aspect_ratio: str = "3:4"  # portrait, for an iPhone held upright (§11)
    image_resolution: Literal["1K", "2K", "4K"] = "1K"

    # The largest EPUB a reader can import (PRODUCT.md §12 "Ingestion"). The parser has its own
    # limits on what's inside the archive.
    max_upload_mb: int = Field(default=50, ge=1)

    # Notifications and Live Activity updates (PRODUCT.md §12 "Real-time flow on the server").
    push_sender: PushSenderKind = PushSenderKind.FAKE

    # The matcher (PRODUCT.md §7 "Confidence -> UX"). Starting values; the locate eval tunes them.
    # Share of the input's words that must match for high confidence, and to not be low.
    match_high_confidence: float = Field(default=0.8, gt=0, le=1)
    match_medium_confidence: float = Field(default=0.5, gt=0, le=1)
    # Fewer matched words than this is low: a blurry photo, or a phrase that's mostly wrong.
    match_min_words_photo: int = Field(default=8, ge=1)
    match_min_words_phrase: int = Field(default=4, ge=1)
    # Another place in the book is a rival candidate at this share of the best one's words.
    match_rival_ratio: float = Field(default=0.85, gt=0, le=1)
    # Books the matcher keeps in memory, a few MB each (§12 "Data stores").
    match_max_books: int = Field(default=32, ge=1)
    # What readers' devices send to locate (OCR text, typed phrases) is deleted after this many
    # days by `bookapp maintenance purge-position-text` (§12 "Retention").
    position_text_retention_days: int = Field(default=90, ge=1)

    @property
    def deployed(self) -> bool:
        return self.env in {Environment.STAGING, Environment.PRODUCTION}

    @property
    def match_thresholds(self) -> "MatchThresholds":
        # Imported here: the pipeline reaches back to this module through db and the adapters.
        from pipeline.matcher import MatchThresholds  # noqa: PLC0415

        return MatchThresholds(
            high=self.match_high_confidence,
            medium=self.match_medium_confidence,
            min_words_photo=self.match_min_words_photo,
            min_words_phrase=self.match_min_words_phrase,
            rival_ratio=self.match_rival_ratio,
        )

    @model_validator(mode="after")
    def _match_bands_are_ordered(self) -> Self:
        if self.match_medium_confidence > self.match_high_confidence:
            msg = "BOOKAPP_MATCH_MEDIUM_CONFIDENCE can't be above BOOKAPP_MATCH_HIGH_CONFIDENCE"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _deployed_envs_set_their_database(self) -> Self:
        if self.deployed and "database_url" not in self.model_fields_set:
            msg = f"BOOKAPP_DATABASE_URL must be set when BOOKAPP_ENV={self.env}"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _deployed_envs_set_their_storage(self) -> Self:
        local = self.storage_backend is StorageBackend.LOCAL
        if self.deployed and local and not self.storage_local_root.is_absolute():
            msg = f"BOOKAPP_STORAGE_LOCAL_ROOT must be an absolute path when BOOKAPP_ENV={self.env}"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _real_adapters_have_a_key(self) -> Self:
        key = self.openrouter_api_key
        if self.model_adapters is ModelAdapters.REAL and not (key and key.get_secret_value()):
            msg = "BOOKAPP_OPENROUTER_API_KEY must be set when BOOKAPP_MODEL_ADAPTERS=real"
            raise ValueError(msg)
        return self


@lru_cache
def get_settings() -> Settings:
    """Settings read once from the process environment."""
    return Settings()
