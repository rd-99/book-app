"""Runtime configuration.

Every setting comes from an environment variable prefixed with ``BOOKAPP_`` (12-factor), so the
same container runs on the laptop (Docker Compose) and later on Cloud Run unchanged.
"""

from enum import StrEnum
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BOOKAPP_", frozen=True, extra="ignore")

    env: Environment = Environment.LOCAL
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Settings read once from the process environment."""
    return Settings()
