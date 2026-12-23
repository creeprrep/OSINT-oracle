import os
import subprocess
import sys
from pathlib import Path

import httpx

from oracle_app.config import Settings
from oracle_app.main import create_app

BACKEND = Path(__file__).resolve().parents[1]


async def test_migration_enables_readiness(tmp_path: Path):
    url = f"sqlite+aiosqlite:///{(tmp_path / 'migrated.db').as_posix()}"
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env={**os.environ, "ORACLE_DATABASE_URL": url},
        check=True,
    )
    app = create_app(Settings(database_url=url))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            response = await client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_invalid_database_url_is_rejected():
    from pydantic import ValidationError

    try:
        Settings(database_url="sqlite:///sync.db")
    except ValidationError as error:
        assert "database_url" in str(error)
    else:
        raise AssertionError("Синхронный URL должен быть отклонён")
