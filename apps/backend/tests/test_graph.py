import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from oracle_app.config import Settings
from oracle_app.main import create_app

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
async def client(tmp_path: Path):
    url = f"sqlite+aiosqlite:///{(tmp_path / 'graph.db').as_posix()}"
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
            yield client


async def make_case(client, title):
    response = await client.post("/api/v1/cases", json={"title": title})
    assert response.status_code == 201
    return "/api/v1/cases/" + response.json()["id"]


async def make_entity(client, path, value):
    response = await client.post(path + "/entities", json={"type": "domain", "value": value})
    assert response.status_code == 201
    return response.json()["id"]


async def test_graph_snapshot_layout_history_and_conflicts(client):
    path = await make_case(client, "Граф")
    other = await make_case(client, "Другое дело")
    source = await make_entity(client, path, "example.com")
    target = await make_entity(client, path, "www.example.com")
    foreign = await make_entity(client, other, "other.example")
    relation = await client.post(
        path + "/relations",
        json={
            "source_id": source,
            "target_id": target,
            "type": "resolves_to",
            "source": "Проверка",
            "explanation": "Запись DNS",
        },
    )
    assert relation.status_code == 201
    graph = (await client.get(path + "/graph")).json()
    assert len(graph["entities"]) == 2 and len(graph["relations"]) == 1
    assert graph["revision"] == 0 and graph["state"] is None
    layout = {
        "positions": {source: {"x": 10, "y": 20}, target: {"x": 30, "y": 40}},
        "viewport": {"pan": {"x": 100, "y": 50}, "zoom": 1.2},
        "expected_revision": 0,
    }
    saved = await client.post(path + "/graph/layouts", json=layout)
    assert saved.status_code == 201 and saved.json()["revision"] == 1
    assert (await client.post(path + "/graph/layouts", json=layout)).status_code == 409
    assert (
        await client.post(
            path + "/graph/layouts",
            json={
                **layout,
                "expected_revision": 1,
                "positions": {foreign: {"x": 0, "y": 0}},
            },
        )
    ).status_code == 422
    assert (
        await client.post(
            path + "/graph/layouts",
            json={
                **layout,
                "expected_revision": 1,
                "viewport": {"pan": {"x": 0, "y": 0}, "zoom": 0},
            },
        )
    ).status_code == 422
    assert (await client.get(path + "/graph/layouts/1")).json() == saved.json()
    assert (await client.get(other + "/graph/layouts/1")).status_code == 404
    assert len((await client.get(path + "/graph/layouts")).json()) == 1
    events = (await client.get(path + "/graph/events")).json()
    assert {event["kind"] for event in events} == {
        "entity.created",
        "relation.created",
        "graph.layout_saved",
    }
    updated = await client.put(
        path + "/entities/" + source, json={"type": "domain", "value": "updated.example"}
    )
    assert updated.status_code == 200
    events = (await client.get(path + "/graph/events")).json()
    change = next(event for event in events if event["kind"] == "entity.updated")
    assert change["details"]["before"]["value"] == "example.com"
    assert change["details"]["after"]["value"] == "updated.example"
    assert (await client.delete(path + "/entities/" + source)).status_code == 204
    assert (
        await client.post(
            path + "/graph/layouts",
            json={
                **layout,
                "expected_revision": 1,
            },
        )
    ).status_code == 422
    assert (await client.get(path + "/graph")).json()["relations"] == []
    assert (
        await client.get("/api/v1/cases/00000000-0000-0000-0000-000000000000/graph")
    ).status_code == 404
