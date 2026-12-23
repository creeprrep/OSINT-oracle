import asyncio
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from fastapi import HTTPException

from oracle_app.config import Settings
from oracle_app.intelligence.api import last_run
from oracle_app.main import create_app

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
async def client(tmp_path: Path):
    last_run.clear()
    url = f"sqlite+aiosqlite:///{(tmp_path / 'tasks.db').as_posix()}"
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


async def wait_for_status(client, path, task_id, statuses):
    for _ in range(200):
        response = await client.get(path + "/tasks")
        task = next(item for item in response.json() if item["id"] == task_id)
        if task["status"] in statuses:
            return task
        await asyncio.sleep(0.02)
    pytest.fail("Задача не перешла в ожидаемое состояние")


async def test_task_finishes_and_is_scoped_to_case(client):
    digest = "a" * 64
    case = (await client.post("/api/v1/cases", json={"title": "Дело", "scope": digest})).json()
    other = (await client.post("/api/v1/cases", json={"title": "Другое"})).json()
    path = "/api/v1/cases/" + case["id"]
    response = await client.post(
        path + "/tasks", json={"module": "threat", "input": {"target": digest}}
    )
    assert response.status_code == 201
    task = await wait_for_status(client, path, response.json()["id"], {"completed", "failed"})
    assert task["status"] == "completed"
    assert task["progress"] == 100 and task["observation_id"]
    assert len((await client.get(path + "/observations")).json()) == 1
    logs = (await client.get(path + "/tasks/" + task["id"] + "/logs")).json()
    assert any(row["message"] == "Проверка идентификатора угрозы" for row in logs)
    foreign = "/api/v1/cases/" + other["id"] + "/tasks/" + task["id"] + "/cancel"
    assert (await client.post(foreign)).status_code == 404


async def test_failed_task_can_be_retried(client):
    case = (await client.post("/api/v1/cases", json={"title": "Дело"})).json()
    path = "/api/v1/cases/" + case["id"]
    response = await client.post(
        path + "/tasks", json={"module": "threat", "input": {"target": "a" * 64}}
    )
    task_id = response.json()["id"]
    task = await wait_for_status(client, path, task_id, {"failed"})
    assert task["attempts"] == 1
    assert (await client.post(path + "/tasks/" + task_id + "/retry")).status_code == 200


async def test_running_task_can_be_cancelled(client, monkeypatch):
    started = asyncio.Event()
    stopped = asyncio.Event()

    async def slow_module(*_args, **_kwargs):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    monkeypatch.setattr("oracle_app.tasks.execute_module", slow_module)
    case = (await client.post("/api/v1/cases", json={"title": "Дело"})).json()
    path = "/api/v1/cases/" + case["id"]
    response = await client.post(
        path + "/tasks", json={"module": "threat", "input": {"target": "a" * 64}}
    )
    task_id = response.json()["id"]
    await asyncio.wait_for(started.wait(), timeout=5)
    cancelled = await client.post(path + "/tasks/" + task_id + "/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert stopped.is_set()
    assert (await client.get(path + "/observations")).json() == []


async def test_transient_error_is_retried_and_logged(client, monkeypatch):
    from oracle_app.intelligence.api import execute_module

    calls = 0

    async def fail_once(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise HTTPException(503, "Временно недоступно")
        return await execute_module(*args, **kwargs)

    monkeypatch.setattr("oracle_app.tasks.execute_module", fail_once)
    digest = "b" * 64
    case = (await client.post("/api/v1/cases", json={"title": "Дело", "scope": digest})).json()
    path = "/api/v1/cases/" + case["id"]
    task = await client.post(
        path + "/tasks", json={"module": "threat", "input": {"target": digest}}
    )
    task_id = task.json()["id"]
    completed = await wait_for_status(client, path, task_id, {"completed", "failed"})
    assert completed["status"] == "completed"
    assert completed["attempts"] == 2
    logs = (await client.get(path + "/tasks/" + task_id + "/logs")).json()
    assert any("Ожидание повтора" in row["message"] for row in logs)


async def test_concurrent_retries_enqueue_only_once(client):
    case = (await client.post("/api/v1/cases", json={"title": "Дело"})).json()
    path = "/api/v1/cases/" + case["id"]
    response = await client.post(
        path + "/tasks", json={"module": "threat", "input": {"target": "a" * 64}}
    )
    task_id = response.json()["id"]
    await wait_for_status(client, path, task_id, {"failed"})
    retry_url = path + "/tasks/" + task_id + "/retry"
    first, second = await asyncio.gather(client.post(retry_url), client.post(retry_url))
    assert sorted((first.status_code, second.status_code)) == [200, 409]


async def test_cancel_rolls_back_uncommitted_observation(client, monkeypatch):
    from oracle_app.intelligence.api import store_result
    from oracle_app.intelligence.registry import ModuleResult

    stored = asyncio.Event()

    async def create_then_wait(case_id, name, payload, session, *, commit):
        await store_result(
            session,
            case_id,
            name,
            payload.target,
            ModuleResult(summary="Результат", findings={}),
            commit=commit,
        )
        stored.set()
        await asyncio.Event().wait()

    monkeypatch.setattr("oracle_app.tasks.execute_module", create_then_wait)
    case = (await client.post("/api/v1/cases", json={"title": "Дело"})).json()
    path = "/api/v1/cases/" + case["id"]
    response = await client.post(
        path + "/tasks", json={"module": "threat", "input": {"target": "a" * 64}}
    )
    await asyncio.wait_for(stored.wait(), timeout=5)
    cancelled = await client.post(path + "/tasks/" + response.json()["id"] + "/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert (await client.get(path + "/observations")).json() == []


async def test_file_task_analysis_and_invalid_input(client):
    case = (await client.post("/api/v1/cases", json={"title": "Файл"})).json()
    path = "/api/v1/cases/" + case["id"]
    response = await client.post(
        path + "/tasks/file/document?filename=report.txt", content=b"https://example.com"
    )
    assert response.status_code == 201
    task = await wait_for_status(client, path, response.json()["id"], {"completed", "failed"})
    assert task["status"] == "completed", task
    observations = (await client.get(path + "/observations")).json()
    assert "https://example.com" in observations[0]["result"]["findings"]["indicators"]
    assert (
        await client.post(path + "/tasks/file/document?filename=../bad.txt", content=b"x")
    ).status_code == 422


async def test_file_cancellation_terminates_child_process(client, monkeypatch):
    import oracle_app.tasks as task_module

    started = asyncio.Event()
    create_process = asyncio.create_subprocess_exec
    children = []

    async def start_slow_process(*_args, **kwargs):
        process = await create_process(
            sys.executable, "-c", "import time; time.sleep(60)", **kwargs
        )
        children.append(process)
        started.set()
        return process

    monkeypatch.setattr(task_module.asyncio, "create_subprocess_exec", start_slow_process)
    case = (await client.post("/api/v1/cases", json={"title": "Файл"})).json()
    path = "/api/v1/cases/" + case["id"]
    response = await client.post(path + "/tasks/file/document?filename=report.txt", content=b"text")
    await asyncio.wait_for(started.wait(), timeout=5)
    cancelled = await client.post(path + "/tasks/" + response.json()["id"] + "/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert children[0].returncode is not None
    assert (await client.get(path + "/observations")).json() == []


async def test_shutdown_terminates_file_process(client, monkeypatch):
    import oracle_app.tasks as task_module

    started = asyncio.Event()
    create_process = asyncio.create_subprocess_exec
    children = []

    async def start_slow_process(*_args, **kwargs):
        process = await create_process(
            sys.executable, "-c", "import time; time.sleep(60)", **kwargs
        )
        children.append(process)
        started.set()
        return process

    monkeypatch.setattr(task_module.asyncio, "create_subprocess_exec", start_slow_process)
    case = (await client.post("/api/v1/cases", json={"title": "Файл"})).json()
    path = "/api/v1/cases/" + case["id"]
    response = await client.post(path + "/tasks/file/document?filename=report.txt", content=b"text")
    assert response.status_code == 201
    await asyncio.wait_for(started.wait(), timeout=5)
    engine = client._transport.app.state.task_engine
    await asyncio.wait_for(engine.close(), timeout=5)
    assert children[0].returncode is not None


async def test_concurrent_submissions_are_all_processed(client, monkeypatch):
    from oracle_app.intelligence.api import store_result
    from oracle_app.intelligence.registry import ModuleResult

    async def run_module(case_id, name, payload, session, *, commit):
        await asyncio.sleep(0.02)
        return await store_result(
            session,
            case_id,
            name,
            payload.target,
            ModuleResult(summary="Результат", findings={}),
            commit=commit,
        )

    monkeypatch.setattr("oracle_app.tasks.execute_module", run_module)
    case = (await client.post("/api/v1/cases", json={"title": "Параллельные задачи"})).json()
    path = "/api/v1/cases/" + case["id"]
    responses = await asyncio.gather(
        *(
            client.post(path + "/tasks", json={"module": "threat", "input": {"target": str(index)}})
            for index in range(10)
        )
    )
    assert all(response.status_code == 201 for response in responses)
    ids = {response.json()["id"] for response in responses}
    assert len(ids) == 10
    for task_id in ids:
        task = await wait_for_status(client, path, task_id, {"completed", "failed"})
        assert task["status"] == "completed"
    assert len((await client.get(path + "/observations")).json()) == 10
