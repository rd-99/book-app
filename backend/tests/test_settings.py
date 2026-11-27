import pytest
from pydantic import ValidationError

from app.settings import LOCAL_DATABASE_URL, Environment, Settings


@pytest.mark.parametrize("env", [Environment.STAGING, Environment.PRODUCTION])
def test_deployed_envs_require_database_url(env: Environment) -> None:
    with pytest.raises(ValidationError, match="BOOKAPP_DATABASE_URL must be set"):
        Settings(env=env)


def test_local_defaults_to_compose_database() -> None:
    settings = Settings(env=Environment.LOCAL)
    assert settings.database_url.get_secret_value() == LOCAL_DATABASE_URL


def test_database_url_hidden_from_repr() -> None:
    settings = Settings(env=Environment.PRODUCTION, database_url="postgresql+asyncpg://u:pw@h/d")
    assert "pw" not in repr(settings)
