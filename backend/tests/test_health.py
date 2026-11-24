from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Environment, Settings


def test_healthz_ok() -> None:
    client = TestClient(create_app(Settings(env=Environment.TEST)))
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
