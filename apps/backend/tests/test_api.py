from pathlib import Path

import httpx
import pytest

from oracle_app.config import Settings
from oracle_app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(database_url=f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}")


@pytest.fixture
async def client(settings: Settings):
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            yield client


async def test_health(client: httpx.AsyncClient):
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_unmigrated_database_is_not_ready(client: httpx.AsyncClient):
    response = await client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "database_unavailable"


async def test_untrusted_host_is_rejected(client: httpx.AsyncClient):
    response = await client.get("/api/v1/health", headers={"host": "evil.example"})
    assert response.status_code == 400


async def test_foreign_origin_is_rejected(client: httpx.AsyncClient):
    response = await client.post("/api/v1/health", headers={"origin": "https://evil.example"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_denied"


async def test_allowed_origin_receives_cors(client: httpx.AsyncClient):
    response = await client.get("/api/v1/health", headers={"origin": "http://localhost:5173"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
