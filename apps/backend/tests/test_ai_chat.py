import asyncio
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from oracle_app.ai.providers import HttpProvider, ProviderError
from oracle_app.config import Settings
from oracle_app.main import create_app

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
async def client(tmp_path: Path):
    url = f"sqlite+aiosqlite:///{(tmp_path / 'chat.db').as_posix()}"
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env={**os.environ, "ORACLE_DATABASE_URL": url},
        check=True,
    )
    app = create_app(Settings(database_url=url, ai_model="test"))
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            yield client


async def test_chat_persists_isolated_history_and_handles_failure(client, monkeypatch):
    conversations = []

    async def respond(_provider, messages):
        conversations.append(messages)
        return "Проверенный ответ"

    monkeypatch.setattr(HttpProvider, "chat", respond)
    first = (await client.post("/api/v1/cases", json={"title": "Первое"})).json()["id"]
    second = (await client.post("/api/v1/cases", json={"title": "Второе"})).json()["id"]
    path = "/api/v1/cases/" + first + "/ai/messages"
    assert (await client.post(path, json={"message": "Вопрос"})).status_code == 201
    assert (await client.post(path, json={"message": "Продолжение"})).status_code == 201
    history = (await client.get(path)).json()
    assert [row["role"] for row in history] == ["user", "assistant", "user", "assistant"]
    assert conversations[1][-2].content == "Проверенный ответ"
    assert (await client.get("/api/v1/cases/" + second + "/ai/messages")).json() == []

    async def fail(_provider, _messages):
        raise ProviderError("Сервис недоступен")

    monkeypatch.setattr(HttpProvider, "chat", fail)
    assert (await client.post(path, json={"message": "Ошибка"})).status_code == 502
    assert len((await client.get(path)).json()) == 4


async def test_stream_chat_saves_only_complete_response(client, monkeypatch):
    async def success(_provider, _messages):
        yield "Часть "
        yield "ответа"

    monkeypatch.setattr(HttpProvider, "stream_chat", success)
    case_id = (await client.post("/api/v1/cases", json={"title": "Чат"})).json()["id"]
    path = "/api/v1/cases/" + case_id + "/ai/messages"
    response = await client.post(path + "/stream", json={"message": "Вопрос"})
    assert response.status_code == 200
    assert '"type": "delta"' in response.text and '"type":"done"' in response.text
    assert [row["content"] for row in (await client.get(path)).json()] == ["Вопрос", "Часть ответа"]

    async def fail(_provider, _messages):
        yield "Неполный ответ"
        raise ProviderError("Ошибка")

    monkeypatch.setattr(HttpProvider, "stream_chat", fail)
    response = await client.post(path + "/stream", json={"message": "Повтор"})
    assert '"type": "error"' in response.text
    assert len((await client.get(path)).json()) == 2


async def test_chat_citations_are_bound_to_current_case_context(client, monkeypatch):
    captured = []

    async def respond(_provider, messages):
        captured.append(messages)
        return "Текущая запись [E1], неизвестная запись [E999] и повтор [E1]."

    async def stream(_provider, messages):
        captured.append(messages)
        yield "Ссылка ["
        yield "E1], неверная [N999]."

    monkeypatch.setattr(HttpProvider, "chat", respond)
    monkeypatch.setattr(HttpProvider, "stream_chat", stream)
    first = (await client.post("/api/v1/cases", json={"title": "Первое"})).json()["id"]
    second = (await client.post("/api/v1/cases", json={"title": "Второе"})).json()["id"]
    base = "/api/v1/cases/" + first
    own = (
        await client.post(base + "/entities", json={"type": "domain", "value": "example.com"})
    ).json()["id"]
    await client.post(
        "/api/v1/cases/" + second + "/entities", json={"type": "domain", "value": "private.example"}
    )
    path = base + "/ai/messages"
    response = await client.post(path, json={"message": "Проверь", "include_case": True})
    assert response.status_code == 201 and response.json()["source_ids"] == [own]
    assert "example.com" in str(captured[-1]) and "private.example" not in str(captured[-1])
    response = await client.post(path + "/stream", json={"message": "Ещё", "include_case": True})
    assert '"type":"done"' in response.text
    history = (await client.get(path)).json()
    assert history[-1]["source_ids"] == [own]
    assert "[источник предыдущего ответа]" in str(captured[-1])
    sources_path = path + "/" + history[-1]["id"] + "/sources"
    assert (await client.get(sources_path)).json()[0]["fields"]["value"] == "example.com"
    assert (
        await client.get(
            "/api/v1/cases/" + second + "/ai/messages/" + history[-1]["id"] + "/sources"
        )
    ).status_code == 404
    assert (await client.get(path + "/" + history[-2]["id"] + "/sources")).status_code == 404
    await client.delete(base + "/entities/" + own)
    assert (await client.get(sources_path)).json()[0]["kind"] == "unavailable"
    response = await client.post(path, json={"message": "Без дела"})
    assert response.json()["source_ids"] == []


async def test_case_context_requires_selection_and_stays_isolated(client, monkeypatch):
    conversations = []

    async def respond(_provider, messages):
        conversations.append(messages)
        return "Ответ"

    monkeypatch.setattr(HttpProvider, "chat", respond)
    first = (await client.post("/api/v1/cases", json={"title": "Первое"})).json()["id"]
    second = (await client.post("/api/v1/cases", json={"title": "Секрет второго"})).json()["id"]
    await client.post(
        "/api/v1/cases/" + first + "/entities", json={"type": "domain", "value": "example.com"}
    )
    await client.post(
        "/api/v1/cases/" + second + "/entities", json={"type": "domain", "value": "other.example"}
    )
    path = "/api/v1/cases/" + first + "/ai/messages"
    assert (await client.post(path, json={"message": "Без контекста"})).status_code == 201
    assert "example.com" not in str(conversations[-1])
    assert (
        await client.post(path, json={"message": "С контекстом", "include_case": True})
    ).status_code == 201
    sent = str(conversations[-1])
    assert "example.com" in sent
    assert "other.example" not in sent and "Секрет второго" not in sent


async def test_agent_validates_output_and_keeps_result_in_case(client, monkeypatch):
    async def respond(_provider, _messages, *, json_mode=False):
        assert json_mode
        return (
            '{"summary":"Предложение","findings":["Проверить источник"],'
            '"limitations":["Нет подтверждения"]}'
        )

    monkeypatch.setattr(HttpProvider, "chat", respond)
    first = (await client.post("/api/v1/cases", json={"title": "Первое"})).json()["id"]
    second = (await client.post("/api/v1/cases", json={"title": "Второе"})).json()["id"]
    path = "/api/v1/cases/" + first + "/ai"
    response = await client.post(path + "/agents/analysis/runs", json={"instruction": "Проверь"})
    assert response.status_code == 201
    assert response.json()["result"]["summary"] == "Предложение"
    assert len((await client.get(path + "/agent-runs")).json()) == 1

    assert (await client.get("/api/v1/cases/" + second + "/ai/agent-runs")).json() == []
    assert (await client.get("/api/v1/cases/" + first + "/entities")).json() == []
    run_id = response.json()["id"]
    assert response.json()["review_status"] == "pending"
    foreign = "/api/v1/cases/" + second + "/ai/agent-runs/" + run_id + "/review"
    assert (await client.post(foreign, json={"status": "accepted"})).status_code == 404
    reviewed = await client.post(
        path + "/agent-runs/" + run_id + "/review", json={"status": "accepted"}
    )
    assert reviewed.status_code == 200 and reviewed.json()["review_status"] == "accepted"
    assert (
        await client.post(path + "/agent-runs/" + run_id + "/review", json={"status": "rejected"})
    ).status_code == 409

    async def invalid(_provider, _messages, *, json_mode=False):
        return '{"summary":""}'

    monkeypatch.setattr(HttpProvider, "chat", invalid)
    assert (
        await client.post(path + "/agents/analysis/runs", json={"instruction": "Проверь"})
    ).status_code == 502
    assert len((await client.get(path + "/agent-runs")).json()) == 1


async def test_agent_queue_persists_result(client, monkeypatch):
    async def respond(_provider, _messages, *, json_mode=False):
        return '{"summary":"Ответ","findings":[],"limitations":[]}'

    monkeypatch.setattr(HttpProvider, "chat", respond)
    case_id = (await client.post("/api/v1/cases", json={"title": "Очередь"})).json()["id"]
    base = "/api/v1/cases/" + case_id
    response = await client.post(base + "/tasks/agent/analysis", json={"instruction": "Проверь"})
    assert response.status_code == 201
    task_id = response.json()["id"]
    for _ in range(200):
        tasks = (await client.get(base + "/tasks")).json()
        task = next(row for row in tasks if row["id"] == task_id)
        if task["status"] in {"completed", "failed"}:
            break
        await asyncio.sleep(0.02)
    assert task["status"] == "completed", task
    runs = (await client.get(base + "/ai/agent-runs")).json()
    assert len(runs) == 1 and runs[0]["result"]["summary"] == "Ответ"


async def test_workflow_passes_results_and_saves_all_roles(client, monkeypatch):
    conversations = []

    async def respond(_provider, messages, *, json_mode=False):
        conversations.append(messages)
        return f'{{"summary":"Ответ роли {len(conversations)}"}}'

    monkeypatch.setattr(HttpProvider, "chat", respond)
    case_id = (await client.post("/api/v1/cases", json={"title": "Цепочка"})).json()["id"]
    base = "/api/v1/cases/" + case_id
    response = await client.post(base + "/tasks/agent/workflow", json={"instruction": "Проверь"})
    assert response.status_code == 201
    task_id = response.json()["id"]
    for _ in range(300):
        tasks = (await client.get(base + "/tasks")).json()
        task = next(row for row in tasks if row["id"] == task_id)
        if task["status"] in {"completed", "failed"}:
            break
        await asyncio.sleep(0.02)
    assert task["status"] == "completed", task
    assert len(conversations) == 5
    assert len(conversations[1]) == 2
    assert "Ответ роли 2" in conversations[2][-1].content
    assert "Ответ роли 1" not in conversations[2][-1].content
    assert "Ответ роли 4" in conversations[4][-1].content
    runs = (await client.get(base + "/ai/agent-runs")).json()
    assert {run["agent"] for run in runs} == {
        "coordinator",
        "analysis",
        "verification",
        "graph",
        "report",
    }
    assert all(run["review_status"] == "pending" for run in runs)


async def test_workflow_cancel_does_not_save_partial_results(client, monkeypatch):
    started = asyncio.Event()
    calls = 0

    async def respond(_provider, _messages, *, json_mode=False):
        nonlocal calls
        calls += 1
        if calls == 2:
            started.set()
            await asyncio.Event().wait()
        return '{"summary":"Ответ"}'

    monkeypatch.setattr(HttpProvider, "chat", respond)
    case_id = (await client.post("/api/v1/cases", json={"title": "Отмена"})).json()["id"]
    base = "/api/v1/cases/" + case_id
    response = await client.post(base + "/tasks/agent/workflow", json={"instruction": "Проверь"})
    await asyncio.wait_for(started.wait(), timeout=5)
    cancelled = await client.post(base + "/tasks/" + response.json()["id"] + "/cancel")
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert (await client.get(base + "/ai/agent-runs")).json() == []


async def test_workflow_does_not_pass_internal_source_ids(monkeypatch):
    from types import SimpleNamespace

    from oracle_app.ai import workflow

    received = []

    async def agent(_case_id, name, _payload, _settings, _session, **kwargs):
        received.append(kwargs["prior_results"])
        return SimpleNamespace(
            agent=name,
            result={
                "summary": "Вывод",
                "source_ids": ["internal-identifier"],
                "proposed_relations": [
                    {
                        "source": "internal-identifier",
                        "target": "P1",
                        "type": "references",
                        "explanation": "Причина",
                    }
                ],
            },
        )

    class Session:
        def add_all(self, runs):
            assert len(runs) == 5

        async def flush(self):
            pass

    async def progress(_message):
        pass

    monkeypatch.setattr(workflow, "execute_agent", agent)
    await workflow.execute_workflow(None, None, None, Session(), progress)
    assert received[1] == []
    assert "Вывод" in str(received[2])
    assert "internal-identifier" not in str(received)


async def test_agent_queue_context_and_cancel(client, monkeypatch):
    started = asyncio.Event()
    captured = []

    async def respond(_provider, messages, execute):
        captured.extend(messages)
        captured.append(await execute("case_context", {}))
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(HttpProvider, "chat_with_tools", respond)
    first = (await client.post("/api/v1/cases", json={"title": "Первое"})).json()["id"]
    second = (await client.post("/api/v1/cases", json={"title": "Другое"})).json()["id"]
    base = "/api/v1/cases/" + first
    await client.post(base + "/entities", json={"type": "domain", "value": "example.com"})
    await client.post(
        "/api/v1/cases/" + second + "/entities", json={"type": "domain", "value": "private.example"}
    )
    response = await client.post(
        base + "/tasks/agent/analysis", json={"instruction": "Проверь", "include_case": True}
    )
    await asyncio.wait_for(started.wait(), timeout=5)
    assert "example.com" in str(captured) and "private.example" not in str(captured)
    cancelled = await client.post(base + "/tasks/" + response.json()["id"] + "/cancel")
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert (await client.get(base + "/ai/agent-runs")).json() == []


async def test_agent_tool_call_with_provider_protocol(client, monkeypatch):
    import json

    original = httpx.AsyncClient
    requests = []

    def respond(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            return httpx.Response(
                200,
                json={
                    "message": {
                        "role": "assistant",
                        "tool_calls": [{"function": {"name": "case_context", "arguments": {}}}],
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": '{"summary":"Проверено","findings":[],"limitations":[]}',
                }
            },
        )

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(respond), **kwargs),
    )
    case_id = (await client.post("/api/v1/cases", json={"title": "Текущее дело"})).json()["id"]
    base = "/api/v1/cases/" + case_id
    await client.post(base + "/entities", json={"type": "domain", "value": "example.com"})
    response = await client.post(
        base + "/ai/agents/analysis/runs",
        json={"instruction": "Проверь", "include_case": True},
    )
    assert response.status_code == 201
    assert response.json()["result"]["summary"] == "Проверено"
    tool_reply = requests[1]["messages"][-1]
    assert tool_reply["role"] == "user" and "example.com" in tool_reply["content"]


async def test_agent_sources_must_be_in_tool_result(client, monkeypatch):
    import json

    first = (await client.post("/api/v1/cases", json={"title": "Первое"})).json()["id"]
    second = (await client.post("/api/v1/cases", json={"title": "Второе"})).json()["id"]
    base = "/api/v1/cases/" + first
    own = (
        await client.post(base + "/entities", json={"type": "domain", "value": "example.com"})
    ).json()["id"]
    foreign = (
        await client.post(
            "/api/v1/cases/" + second + "/entities",
            json={"type": "domain", "value": "other.example"},
        )
    ).json()["id"]
    selected = "E1"

    async def respond(_provider, _messages, execute):
        await execute("case_context", {})
        return json.dumps({"summary": "Результат", "source_ids": [selected]})

    monkeypatch.setattr(HttpProvider, "chat_with_tools", respond)
    endpoint = base + "/ai/agents/analysis/runs"
    payload = {"instruction": "Проверь", "include_case": True}
    response = await client.post(endpoint, json=payload)
    assert response.status_code == 201 and response.json()["result"]["source_ids"] == [own]
    sources_path = base + "/ai/agent-runs/" + response.json()["id"] + "/sources"
    sources = (await client.get(sources_path)).json()
    assert sources[0]["kind"] == "entity" and sources[0]["fields"]["value"] == "example.com"
    foreign_path = (
        "/api/v1/cases/" + second + "/ai/agent-runs/" + response.json()["id"] + "/sources"
    )
    assert (await client.get(foreign_path)).status_code == 404
    selected = foreign
    assert (await client.post(endpoint, json=payload)).status_code == 502
    selected = "E999"
    assert (await client.post(endpoint, json=payload)).status_code == 502
    assert len((await client.get(base + "/ai/agent-runs")).json()) == 1
    target = (
        await client.post(base + "/entities", json={"type": "domain", "value": "www.example.com"})
    ).json()["id"]
    relation = await client.post(
        base + "/relations",
        json={
            "source_id": own,
            "target_id": target,
            "type": "references",
            "source": "Проверка",
            "explanation": "Связь записей",
        },
    )
    note = await client.post(base + "/notes", json={"title": "Источник", "body": "Текст"})
    assert relation.status_code == 201 and note.status_code == 201
    from oracle_app.models import AgentRun

    async with client._transport.app.state.sessions() as session:
        run = await session.get(AgentRun, response.json()["id"])
        run.result = {
            **run.result,
            "source_ids": [own, relation.json()["id"], note.json()["id"], own],
        }
        await session.commit()
    sources = (await client.get(sources_path)).json()
    assert [source["kind"] for source in sources] == ["entity", "relation", "note"]
    assert sources[1]["fields"]["explanation"] == "Связь записей"
    assert sources[2]["fields"]["body"] == "Текст"
    async with client._transport.app.state.sessions() as session:
        run = await session.get(AgentRun, response.json()["id"])
        run.result = {**run.result, "source_ids": [own]}
        await session.commit()
    assert (await client.delete(base + "/entities/" + own)).status_code == 204
    assert (await client.get(sources_path)).json() == [
        {"id": own, "kind": "unavailable", "fields": {}}
    ]
    async with client._transport.app.state.sessions() as session:
        run = await session.get(AgentRun, response.json()["id"])
        run.result = {**run.result, "source_ids": [foreign]}
        await session.commit()
    assert (await client.get(sources_path)).json() == [
        {"id": foreign, "kind": "unavailable", "fields": {}}
    ]


async def test_graph_proposals_are_validated_and_do_not_change_case(client, monkeypatch):
    import json

    case_id = (await client.post("/api/v1/cases", json={"title": "Предложения"})).json()["id"]
    base = "/api/v1/cases/" + case_id
    entity_id = (
        await client.post(base + "/entities", json={"type": "domain", "value": "example.com"})
    ).json()["id"]
    proposal = {
        "summary": "Предложения для проверки",
        "source_ids": ["E1"],
        "proposed_entities": [
            {"id": "P1", "type": "domain", "value": "example.org", "explanation": "Гипотеза"}
        ],
        "proposed_relations": [
            {"source": "E1", "target": "P1", "type": "references", "explanation": "Проверить"}
        ],
    }

    async def respond(_provider, _messages, execute, *, output_schema, prefetch_case):
        assert prefetch_case
        assert "proposed_entities" in output_schema["properties"]
        relation_type = output_schema["properties"]["proposed_relations"]["items"]["properties"][
            "type"
        ]
        assert "references" in relation_type["enum"] and "domain" not in relation_type["enum"]
        await execute("case_context", {})
        return json.dumps(proposal)

    monkeypatch.setattr(HttpProvider, "chat_with_tools", respond)
    endpoint = base + "/ai/agents/graph/runs"
    payload = {"instruction": "Предложи связи", "include_case": True}
    response = await client.post(endpoint, json=payload)
    assert response.status_code == 201, response.text
    result = response.json()["result"]
    assert result["proposed_entities"][0]["value"] == "example.org"
    assert result["proposed_relations"][0]["source"] == entity_id
    assert result["proposed_relations"][0]["target"] == "P1"
    assert len((await client.get(base + "/entities")).json()) == 1
    assert (await client.get(base + "/relations")).json() == []
    proposal["proposed_relations"][0]["source"] = "E999"
    assert (await client.post(endpoint, json=payload)).status_code == 502
    proposal["proposed_relations"][0]["source"] = "P1"
    assert (await client.post(endpoint, json=payload)).status_code == 502
    proposal["proposed_relations"] = []
    proposal["proposed_entities"].append(dict(proposal["proposed_entities"][0]))
    assert (await client.post(endpoint, json=payload)).status_code == 502
    proposal["proposed_entities"] = [
        {"id": "P1", "type": "domain", "value": "example.com", "explanation": "Дубликат"}
    ]
    assert (await client.post(endpoint, json=payload)).status_code == 502


async def test_graph_apply_requires_review_and_is_atomic(client, monkeypatch):
    import json

    first = (await client.post("/api/v1/cases", json={"title": "Первое"})).json()["id"]
    second = (await client.post("/api/v1/cases", json={"title": "Второе"})).json()["id"]
    base = "/api/v1/cases/" + first
    existing = (
        await client.post(base + "/entities", json={"type": "domain", "value": "example.com"})
    ).json()["id"]

    async def respond(_provider, _messages, execute, **_kwargs):
        await execute("case_context", {})
        return json.dumps(
            {
                "summary": "Предложения",
                "source_ids": ["E1"],
                "proposed_entities": [
                    {
                        "id": "P1",
                        "type": "domain",
                        "value": "example.org",
                        "explanation": "Гипотеза",
                    }
                ],
                "proposed_relations": [
                    {"source": "E1", "target": "P1", "type": "references", "explanation": "Заметка"}
                ],
            }
        )

    monkeypatch.setattr(HttpProvider, "chat_with_tools", respond)
    response = await client.post(
        base + "/ai/agents/graph/runs", json={"instruction": "Проверь", "include_case": True}
    )
    run_id = response.json()["id"]
    apply = base + "/ai/agent-runs/" + run_id + "/apply-graph"
    assert (await client.post(apply)).status_code == 409
    assert (
        await client.post("/api/v1/cases/" + second + "/ai/agent-runs/" + run_id + "/apply-graph")
    ).status_code == 404
    assert (
        await client.post(
            base + "/ai/agent-runs/" + run_id + "/review", json={"status": "accepted"}
        )
    ).status_code == 200
    results = await asyncio.gather(client.post(apply), client.post(apply))
    assert sorted(result.status_code for result in results) == [200, 409]
    entities = (await client.get(base + "/entities")).json()
    added = next(entity for entity in entities if entity["value"] == "example.org")
    assert len(entities) == 2 and added["verification"] == "unverified"
    assert run_id in added["source"]
    relations = (await client.get(base + "/relations")).json()
    assert len(relations) == 1
    assert relations[0]["source_id"] == existing and relations[0]["target_id"] == added["id"]
    assert relations[0]["verification"] == "unverified"
    events = (await client.get(base + "/events")).json()
    assert sum(event["kind"] == "ai.graph_applied" for event in events) == 1
    assert (await client.get(base + "/ai/agent-runs")).json()[0]["graph_applied_at"] is not None


async def test_graph_apply_rejects_new_duplicate_without_partial_changes(client, monkeypatch):
    import json

    async def respond(_provider, _messages, **_kwargs):
        return json.dumps(
            {
                "summary": "Предложения",
                "proposed_entities": [
                    {
                        "id": "P1",
                        "type": "domain",
                        "value": "example.org",
                        "explanation": "Проверить",
                    },
                    {
                        "id": "P2",
                        "type": "domain",
                        "value": "example.net",
                        "explanation": "Проверить",
                    },
                ],
            }
        )

    monkeypatch.setattr(HttpProvider, "chat", respond)
    case_id = (await client.post("/api/v1/cases", json={"title": "Дубликат"})).json()["id"]
    base = "/api/v1/cases/" + case_id
    run_id = (
        await client.post(base + "/ai/agents/graph/runs", json={"instruction": "Проверь"})
    ).json()["id"]
    await client.post(base + "/ai/agent-runs/" + run_id + "/review", json={"status": "accepted"})
    await client.post(base + "/entities", json={"type": "domain", "value": "example.net"})
    response = await client.post(base + "/ai/agent-runs/" + run_id + "/apply-graph")
    assert response.status_code == 409
    entities = (await client.get(base + "/entities")).json()
    assert [entity["value"] for entity in entities] == ["example.net"]
    assert (await client.get(base + "/ai/agent-runs")).json()[0]["graph_applied_at"] is None


async def test_graph_apply_rolls_back_new_entities_when_relation_already_exists(
    client, monkeypatch
):
    import json

    async def respond(_provider, _messages, execute, **_kwargs):
        await execute("case_context", {})
        return json.dumps(
            {
                "summary": "Предложения",
                "proposed_entities": [
                    {
                        "id": "P1",
                        "type": "domain",
                        "value": "example.org",
                        "explanation": "Проверить",
                    }
                ],
                "proposed_relations": [
                    {
                        "source": "E1",
                        "target": "E2",
                        "type": "references",
                        "explanation": "Проверить",
                    }
                ],
            }
        )

    monkeypatch.setattr(HttpProvider, "chat_with_tools", respond)
    case_id = (await client.post("/api/v1/cases", json={"title": "Конфликт связи"})).json()["id"]
    base = "/api/v1/cases/" + case_id
    for value in ("first.example", "second.example"):
        await client.post(base + "/entities", json={"type": "domain", "value": value})
    response = await client.post(
        base + "/ai/agents/graph/runs", json={"instruction": "Проверь", "include_case": True}
    )
    assert response.status_code == 201
    run_id = response.json()["id"]
    relation = response.json()["result"]["proposed_relations"][0]
    await client.post(base + "/ai/agent-runs/" + run_id + "/review", json={"status": "accepted"})
    created = await client.post(
        base + "/relations",
        json={
            "source_id": relation["source"],
            "target_id": relation["target"],
            "type": "references",
            "source": "Ручная проверка",
            "explanation": "Проверено",
        },
    )
    assert created.status_code == 201
    response = await client.post(base + "/ai/agent-runs/" + run_id + "/apply-graph")
    assert response.status_code == 409
    assert len((await client.get(base + "/entities")).json()) == 2
    assert len((await client.get(base + "/relations")).json()) == 1
    assert (await client.get(base + "/ai/agent-runs")).json()[0]["graph_applied_at"] is None


async def test_graph_apply_rejects_removed_source(client, monkeypatch):
    import json

    async def respond(_provider, _messages, execute, **_kwargs):
        await execute("case_context", {})
        return json.dumps(
            {
                "summary": "Предложение",
                "source_ids": ["E1"],
                "proposed_entities": [
                    {
                        "id": "P1",
                        "type": "domain",
                        "value": "example.org",
                        "explanation": "Проверить",
                    }
                ],
            }
        )

    monkeypatch.setattr(HttpProvider, "chat_with_tools", respond)
    case_id = (await client.post("/api/v1/cases", json={"title": "Удалённый источник"})).json()[
        "id"
    ]
    base = "/api/v1/cases/" + case_id
    source_id = (
        await client.post(base + "/entities", json={"type": "domain", "value": "example.com"})
    ).json()["id"]
    response = await client.post(
        base + "/ai/agents/graph/runs", json={"instruction": "Проверь", "include_case": True}
    )
    assert response.status_code == 201
    run_id = response.json()["id"]
    await client.post(base + "/ai/agent-runs/" + run_id + "/review", json={"status": "accepted"})
    await client.delete(base + "/entities/" + source_id)
    response = await client.post(base + "/ai/agent-runs/" + run_id + "/apply-graph")
    assert response.status_code == 409
    assert (await client.get(base + "/entities")).json() == []
    assert (await client.get(base + "/ai/agent-runs")).json()[0]["graph_applied_at"] is None


async def test_agent_keeps_same_case_snapshot_on_repeated_tool_calls(client, monkeypatch):
    import json

    from oracle_app.ai.api import tools
    from oracle_app.ai.tools import ToolError

    case_id = (await client.post("/api/v1/cases", json={"title": "Снимок"})).json()["id"]
    base = "/api/v1/cases/" + case_id
    first = (
        await client.post(base + "/entities", json={"type": "domain", "value": "first.example"})
    ).json()["id"]
    second = (
        await client.post(base + "/entities", json={"type": "domain", "value": "second.example"})
    ).json()["id"]
    reads = 0

    async def changing_case(_case_id, _session):
        nonlocal reads
        reads += 1
        selected = first if reads == 1 else second
        return {"title": "Снимок", "entities": [{"id": selected}], "relations": [], "notes": []}

    async def respond(_provider, _messages, execute):
        initial = await execute("case_context", {})
        repeated = await execute("case_context", {})
        assert initial == repeated
        for name, arguments in (
            ("case_context", {"case_id": "другое дело"}),
            ("delete_case", {}),
        ):
            try:
                await execute(name, arguments)
            except ToolError:
                pass
            else:
                raise AssertionError("Повторный вызов должен проверять инструмент и параметры")
        return json.dumps({"summary": "Ответ", "source_ids": ["E1"]})

    monkeypatch.setitem(tools._tools, "case_context", changing_case)
    monkeypatch.setattr(HttpProvider, "chat_with_tools", respond)
    response = await client.post(
        base + "/ai/agents/analysis/runs", json={"instruction": "Проверь", "include_case": True}
    )
    assert response.status_code == 201
    assert response.json()["result"]["source_ids"] == [first]
    assert reads == 1
