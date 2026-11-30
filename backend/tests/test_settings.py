import pytest
from pydantic import ValidationError

from app.settings import LOCAL_DATABASE_URL, Environment, Settings


@pytest.mark.parametrize("env", [Environment.STAGING, Environment.PRODUCTION])
def test_deployed_envs_require_database_url(env: Environment) -> None:
    with pytest.raises(ValidationError, match="BOOKAPP_DATABASE_URL must be set"):
        Settings(env=env, storage_local_root="/srv/bookapp/storage")


def test_local_defaults_to_compose_database() -> None:
    settings = Settings(env=Environment.LOCAL)
    assert settings.database_url.get_secret_value() == LOCAL_DATABASE_URL


def test_database_url_hidden_from_repr() -> None:
    settings = Settings(
        env=Environment.PRODUCTION,
        database_url="postgresql+asyncpg://u:pw@h/d",
        storage_local_root="/srv/bookapp/storage",
    )
    assert "pw" not in repr(settings)


@pytest.mark.parametrize("env", [Environment.STAGING, Environment.PRODUCTION])
def test_deployed_envs_require_an_absolute_storage_root(env: Environment) -> None:
    url = "postgresql+asyncpg://u:pw@h/d"
    with pytest.raises(ValidationError, match="BOOKAPP_STORAGE_LOCAL_ROOT must be an absolute"):
        Settings(env=env, database_url=url)
    assert Settings(env=env, database_url=url, storage_local_root="/srv/bookapp/storage")


def test_local_storage_defaults_to_the_gitignored_data_dir() -> None:
    assert str(Settings(env=Environment.LOCAL).storage_local_root) == ".data/storage"
