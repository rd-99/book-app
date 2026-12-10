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


def test_match_thresholds_default_to_the_matchers_own() -> None:
    from pipeline.matcher import DEFAULT_THRESHOLDS  # noqa: PLC0415

    assert Settings().match_thresholds == DEFAULT_THRESHOLDS
    assert Settings().match_max_books == 32


def test_match_thresholds_come_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOOKAPP_MATCH_HIGH_CONFIDENCE", "0.9")
    monkeypatch.setenv("BOOKAPP_MATCH_MEDIUM_CONFIDENCE", "0.6")
    monkeypatch.setenv("BOOKAPP_MATCH_MIN_WORDS_PHOTO", "12")
    monkeypatch.setenv("BOOKAPP_MATCH_MIN_WORDS_PHRASE", "5")
    monkeypatch.setenv("BOOKAPP_MATCH_RIVAL_RATIO", "0.7")
    thresholds = Settings().match_thresholds
    assert (thresholds.high, thresholds.medium, thresholds.rival_ratio) == (0.9, 0.6, 0.7)
    assert (thresholds.min_words_photo, thresholds.min_words_phrase) == (12, 5)


def test_the_medium_band_cant_sit_above_the_high_band() -> None:
    with pytest.raises(ValidationError, match="BOOKAPP_MATCH_MEDIUM_CONFIDENCE"):
        Settings(match_high_confidence=0.5, match_medium_confidence=0.6)
    with pytest.raises(ValidationError):
        Settings(match_high_confidence=1.5)


def test_position_text_is_kept_for_90_days_unless_set() -> None:
    assert Settings().position_text_retention_days == 90
    assert Settings(position_text_retention_days=30).position_text_retention_days == 30
    with pytest.raises(ValidationError):
        Settings(position_text_retention_days=0)
