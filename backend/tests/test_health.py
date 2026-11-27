from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Environment, Settings

# Port 1 on localhost refuses connections immediately: a database that is down.
UNREACHABLE_DATABASE_URL = "postgresql+asyncpg://bookapp:bookapp@127.0.0.1:1/bookapp_test"


def test_healthz_ok_without_touching_the_database() -> None:
    settings = Settings(env=Environment.TEST, database_url=UNREACHABLE_DATABASE_URL)
    with TestClient(create_app(settings)) as client:
        response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readyz_ok_when_database_answers(database_url: str) -> None:
    settings = Settings(env=Environment.TEST, database_url=database_url)
    with TestClient(create_app(settings)) as client:
        response = client.get("/readyz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_readyz_503_when_database_unreachable() -> None:
    settings = Settings(env=Environment.TEST, database_url=UNREACHABLE_DATABASE_URL)
    with TestClient(create_app(settings)) as client:
        response = client.get("/readyz")
    assert response.status_code == 503
    # No hostnames, ports or error text leak into the response.
    assert response.json() == {"status": "unavailable", "database": "unreachable"}
