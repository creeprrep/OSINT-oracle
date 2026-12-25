import os
import sqlite3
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


def test_chat_sources_migration_preserves_existing_messages(tmp_path: Path):
    database = tmp_path / "previous.db"
    env = {**os.environ, "ORACLE_DATABASE_URL": f"sqlite+aiosqlite:///{database.as_posix()}"}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "0011_agent_review"],
        cwd=BACKEND,
        env=env,
        check=True,
    )
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO cases (id, title, description, goal, scope, priority, status, tags, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("case", "Дело", "", "", "", "medium", "open", "[]", "2026", "2026"),
        )
        connection.execute(
            "INSERT INTO chat_messages (id, case_id, role, content, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("message", "case", "assistant", "Старый ответ", "2026"),
        )
        connection.execute(
            "INSERT INTO agent_runs (id, case_id, agent, instruction, result, "
            "created_at, review_status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("run", "case", "graph", "Проверь", "{}", "2026", "accepted"),
        )
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, env=env, check=True
    )
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT content, source_ids FROM chat_messages").fetchone() == (
            "Старый ответ",
            "[]",
        )
        assert connection.execute(
            "SELECT review_status, graph_applied_at FROM agent_runs"
        ).fetchone() == ("accepted", None)
