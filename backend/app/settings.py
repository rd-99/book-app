"""Runtime configuration.

Every setting comes from an environment variable prefixed with ``BOOKAPP_`` (12-factor), so the
same container runs on the laptop (Docker Compose) and later on Cloud Run unchanged.
"""

from enum import StrEnum
from functools import lru_cache
from typing import Literal, Self

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The dev Postgres from docker-compose.yml, reached from the host.
LOCAL_DATABASE_URL = "postgresql+asyncpg://bookapp:bookapp@localhost:5432/bookapp"


class Environment(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="BOOKAPP_", frozen=True, extra="ignore")

    env: Environment = Environment.LOCAL
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Secret, so it never shows up in logs or reprs. Use .get_secret_value() to read it.
    database_url: SecretStr = SecretStr(LOCAL_DATABASE_URL)

    @model_validator(mode="after")
    def _deployed_envs_set_their_database(self) -> Self:
        deployed = self.env in {Environment.STAGING, Environment.PRODUCTION}
        if deployed and "database_url" not in self.model_fields_set:
            msg = f"BOOKAPP_DATABASE_URL must be set when BOOKAPP_ENV={self.env}"
            raise ValueError(msg)
        return self


@lru_cache
def get_settings() -> Settings:
    """Settings read once from the process environment."""
    return Settings()
