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
    url = f"sqlite+aiosqlite:///{(tmp_path / 'cases.db').as_posix()}"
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


async def create_case(client, title):
    response = await client.post("/api/v1/cases", json={"title": title, "tags": ["test"]})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def test_case_lifecycle_and_audit(client):
    case_id = await create_case(client, "Первое дело")
    path = f"/api/v1/cases/{case_id}"
    response = await client.put(path, json={"title": "Архив", "status": "archived"})
    assert response.status_code == 200
    assert response.json()["status"] == "archived"
    summary = (await client.get(path + "/summary")).json()
    assert summary == {
        "entities": 0,
        "verified_entities": 0,
        "relations": 0,
        "notes": 0,
        "events": 2,
    }
    events = (await client.get(path + "/events")).json()
    assert {event["kind"] for event in events} == {"case.created", "case.updated"}
    assert (await client.delete(path)).status_code == 204
    assert (await client.get(path)).status_code == 404
    assert (await client.get("/api/v1/cases")).json() == []


async def test_entities_relations_notes_and_isolation(client):
    first = await create_case(client, "Первое дело")
    second = await create_case(client, "Второе дело")
    path = f"/api/v1/cases/{first}"
    other = f"/api/v1/cases/{second}"

    async def entity(base, value):
        response = await client.post(base + "/entities", json={"type": "domain", "value": value})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    source = await entity(path, "example.com")
    target = await entity(path, "www.example.com")
    foreign = await entity(other, "other.example")
    relation = {
        "source_id": source,
        "target_id": target,
        "type": "references",
        "source": "Ручная проверка",
        "explanation": "Публичная ссылка",
    }
    assert (
        await client.post(path + "/relations", json={**relation, "target_id": foreign})
    ).status_code == 404
    response = await client.post(path + "/relations", json=relation)
    assert response.status_code == 201, response.text
    relation_id = response.json()["id"]
    assert (await client.delete(other + "/entities/" + source)).status_code == 404
    note = await client.post(
        path + "/notes", json={"title": "Заметка", "body": "Проверить источник"}
    )
    assert note.status_code == 201
    assert (
        await client.put(
            path + "/notes/" + note.json()["id"], json={"title": "Обновлено", "body": "Проверено"}
        )
    ).status_code == 200
    assert (await client.delete(path + "/entities/" + source)).status_code == 204
    assert (await client.get(path + "/relations")).json() == []
    assert (await client.delete(path + "/relations/" + relation_id)).status_code == 404
    assert (await client.get(other + "/notes")).json() == []


async def test_validation_rejects_invalid_input(client):
    assert (await client.post("/api/v1/cases", json={"title": " "})).status_code == 422
    case_id = await create_case(client, "Дело")
    path = f"/api/v1/cases/{case_id}/entities"
    assert (
        await client.post(path, json={"type": "domain", "value": "x", "confidence": 101})
    ).status_code == 422
    assert (await client.post(path, json={"type": "unknown", "value": "x"})).status_code == 422
    assert (
        await client.post(path, json={"type": "domain", "value": "x", "tags": ["A", "a"]})
    ).status_code == 422


async def test_manual_merge_preserves_snapshot_and_relinks(client):
    case_id = await create_case(client, "Merge test")
    base = f"/api/v1/cases/{case_id}"
    ids = []
    for value in ("example.com", "example.com", "other.example"):
        response = await client.post(base + "/entities", json={"type": "domain", "value": value})
        assert response.status_code == 201
        ids.append(response.json()["id"])
    source, target, other = ids
    duplicates = await client.get(base + f"/entities/{source}/duplicates")
    assert [item["id"] for item in duplicates.json()] == [target]
    assert len((await client.get(base + "/entities", params={"q": "example.com"})).json()) == 2
    relation = await client.post(
        base + "/relations",
        json={
            "source_id": source,
            "target_id": other,
            "type": "references",
            "source": "Manual",
            "explanation": "Public reference",
        },
    )
    assert relation.status_code == 201
    response = await client.post(base + f"/entities/{source}/merge", json={"target_id": target})
    assert response.status_code == 200
    assert (await client.get(base + f"/entities/{source}")).status_code == 404
    assert (await client.get(base + "/relations")).json()[0]["source_id"] == target
    assert len((await client.get(base + "/notes")).json()) == 1
    assert (
        await client.post(base + f"/entities/{target}/merge", json={"target_id": target})
    ).status_code == 422
