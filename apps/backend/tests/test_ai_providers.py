import httpx
import pytest

from oracle_app.ai.providers import HttpProvider, Message, ProviderError


@pytest.mark.parametrize(
    ("ollama", "response", "path"),
    [
        (True, {"message": {"content": "Ответ"}}, "/api/chat"),
        (False, {"choices": [{"message": {"content": "Ответ"}}]}, "/chat/completions"),
    ],
)
async def test_provider_response(monkeypatch, ollama, response, path):
    original = httpx.AsyncClient
    requests = []

    def transport(request):
        requests.append(request)
        return httpx.Response(200, json=response)

    def client(**kwargs):
        return original(transport=httpx.MockTransport(transport), **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client)
    provider = HttpProvider("http://127.0.0.1:11434", "model", ollama=ollama)
    assert await provider.chat([Message(role="user", content="Вопрос")]) == "Ответ"
    assert requests[0].url.path == path


def test_provider_rejects_unsafe_configuration():
    with pytest.raises(ValueError):
        HttpProvider("http://example.com", "model")
    with pytest.raises(ValueError):
        HttpProvider("https://example.com", "model", ollama=True)


async def test_invalid_response_is_reported(monkeypatch):
    original = httpx.AsyncClient

    def client(**kwargs):
        return original(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json={})), **kwargs
        )

    monkeypatch.setattr(httpx, "AsyncClient", client)
    with pytest.raises(ProviderError):
        await HttpProvider("http://localhost:11434", "model", ollama=True).chat(
            [Message(role="user", content="Вопрос")]
        )


async def test_provider_rejects_response_that_exceeds_history_limit(monkeypatch):
    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(200, json={"message": {"content": "а" * 100_001}})
            ),
            **kwargs,
        ),
    )
    with pytest.raises(ProviderError):
        await HttpProvider("http://localhost:11434", "model", ollama=True).chat(
            [Message(role="user", content="Вопрос")]
        )


@pytest.mark.parametrize("ollama", [True, False])
async def test_stream_chat_requires_completion(monkeypatch, ollama):
    original = httpx.AsyncClient
    complete = True

    def transport(_request):
        if ollama:
            content = '{"message":{"content":"Ответ"},"done":false}\n'
            if complete:
                content += '{"message":{"content":"!"},"done":true}\n'
        else:
            content = 'data: {"choices":[{"delta":{"content":"Ответ"}}]}\n\n'
            if complete:
                content += 'data: {"choices":[{"delta":{"content":"!"}}]}\n\ndata: [DONE]\n\n'
        return httpx.Response(200, content=content.encode())

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(transport), **kwargs),
    )
    provider = HttpProvider("http://localhost:11434", "model", ollama=ollama)
    messages = [Message(role="user", content="Вопрос")]
    assert "".join([chunk async for chunk in provider.stream_chat(messages)]) == "Ответ!"
    complete = False
    with pytest.raises(ProviderError):
        _ = [chunk async for chunk in provider.stream_chat(messages)]


@pytest.mark.parametrize("ollama", [True, False])
async def test_stream_chat_rejects_truncated_completion(monkeypatch, ollama):
    original = httpx.AsyncClient
    content = (
        '{"message":{"content":"Часть"},"done":true,"done_reason":"length"}\n'
        if ollama
        else 'data: {"choices":[{"delta":{"content":"Часть"},'
        '"finish_reason":"length"}]}\n\ndata: [DONE]\n\n'
    )
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, content=content.encode())),
            **kwargs,
        ),
    )
    provider = HttpProvider("http://localhost:11434", "model", ollama=ollama)
    with pytest.raises(ProviderError):
        _ = [
            chunk async for chunk in provider.stream_chat([Message(role="user", content="Вопрос")])
        ]


@pytest.mark.parametrize("ollama", [True, False])
async def test_tool_call_and_response(monkeypatch, ollama):
    original = httpx.AsyncClient
    requests = []

    def transport(request):
        import json

        requests.append(json.loads(request.content))
        if len(requests) == 1:
            message = {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": "call-1",
                        "type": "function",
                        "function": {"name": "case_context", "arguments": {} if ollama else "{}"},
                    }
                ],
            }
        else:
            message = {"role": "assistant", "content": '{"summary":"готово"}'}
        return httpx.Response(
            200, json={"message": message} if ollama else {"choices": [{"message": message}]}
        )

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(transport), **kwargs),
    )

    async def execute(name, arguments):
        assert name == "case_context" and arguments == {}
        return {"title": "Дело"}

    provider = HttpProvider("http://localhost:11434", "model", ollama=ollama)
    assert (
        await provider.chat_with_tools([Message(role="user", content="Вопрос")], execute)
        == '{"summary":"готово"}'
    )
    if ollama:
        assert requests[0]["think"] is False
        assert "Дело" in requests[1]["messages"][-1]["content"]
        assert requests[1]["format"]["type"] == "object"
    else:
        assert requests[1]["messages"][-2]["role"] == "tool"


async def test_ollama_empty_initial_response_requests_structured_result(monkeypatch):
    import json

    original = httpx.AsyncClient
    requests = []

    def transport(request):
        requests.append(json.loads(request.content))
        content = "" if len(requests) == 1 else '{"summary":"нет данных"}'
        return httpx.Response(200, json={"message": {"content": content}})

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(transport), **kwargs),
    )

    async def execute(name, arguments):
        assert name == "case_context" and arguments == {}
        return {"title": "Тестовое дело"}

    result = await HttpProvider("http://localhost:11434", "model", ollama=True).chat_with_tools(
        [Message(role="user", content="Вопрос")], execute
    )
    assert json.loads(result)["summary"] == "нет данных"
    assert requests[1]["format"]["type"] == "object"
    assert "Тестовое дело" in requests[1]["messages"][-1]["content"]


async def test_tool_call_rejects_unregistered_name(monkeypatch):
    from oracle_app.ai.tools import ToolError

    original = httpx.AsyncClient
    message = {
        "message": {
            "role": "assistant",
            "tool_calls": [{"function": {"name": "delete_case", "arguments": {}}}],
        }
    }
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=message)), **kwargs
        ),
    )

    async def execute(_name, _arguments):
        raise ToolError("Инструмент не разрешён")

    with pytest.raises(ProviderError):
        await HttpProvider("http://localhost:11434", "model", ollama=True).chat_with_tools(
            [Message(role="user", content="Вопрос")], execute
        )


@pytest.mark.parametrize("ollama", [True, False])
async def test_graph_prefetch_uses_only_registered_case_context(monkeypatch, ollama):
    import json

    original = httpx.AsyncClient
    requests = []
    calls = []

    def transport(request):
        requests.append(json.loads(request.content))
        message = {"content": '{"summary":"готово"}'}
        return httpx.Response(
            200, json={"message": message} if ollama else {"choices": [{"message": message}]}
        )

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(transport), **kwargs),
    )

    async def execute(name, arguments):
        calls.append((name, arguments))
        return {"title": "Дело"}

    schema = {"type": "object", "properties": {"summary": {"type": "string"}}}
    provider = HttpProvider("http://localhost:11434", "model", ollama=ollama)
    result = await provider.chat_with_tools(
        [Message(role="user", content="Вопрос")],
        execute,
        output_schema=schema,
        prefetch_case=True,
    )
    assert json.loads(result)["summary"] == "готово"
    assert calls == [("case_context", {})]
    assert "tools" not in requests[0]
    if ollama:
        assert requests[0]["format"] == schema
    else:
        assert requests[0]["response_format"] == {"type": "json_object"}
    assert "Дело" in requests[0]["messages"][-1]["content"]


async def test_openai_context_is_provided_when_model_skips_tool(monkeypatch):
    import json

    original = httpx.AsyncClient
    requests = []
    calls = []

    def transport(request):
        requests.append(json.loads(request.content))
        content = (
            '{"summary":"без контекста"}' if len(requests) == 1 else '{"summary":"с контекстом"}'
        )
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(transport), **kwargs),
    )

    async def execute(name, arguments):
        calls.append((name, arguments))
        return {"title": "Текущее дело"}

    provider = HttpProvider("http://localhost:11434/v1", "model")
    answer = await provider.chat_with_tools([Message(role="user", content="Вопрос")], execute)
    assert json.loads(answer)["summary"] == "с контекстом"
    assert calls == [("case_context", {})]
    assert "Текущее дело" in requests[1]["messages"][-1]["content"]
    assert "tools" not in requests[1]


async def test_tool_calls_are_bounded(monkeypatch):
    original = httpx.AsyncClient
    message = {
        "message": {
            "role": "assistant",
            "tool_calls": [{"function": {"name": "case_context", "arguments": {}}}],
        }
    }
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, json=message)), **kwargs
        ),
    )
    calls = 0

    async def execute(_name, _arguments):
        nonlocal calls
        calls += 1
        return {}

    with pytest.raises(ProviderError, match="лимит"):
        await HttpProvider("http://localhost:11434", "model", ollama=True).chat_with_tools(
            [Message(role="user", content="Вопрос")], execute
        )
    assert calls == 3
