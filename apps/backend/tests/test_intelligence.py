import io
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from PIL import Image

from oracle_app.config import Settings
from oracle_app.intelligence import modules
from oracle_app.intelligence.api import last_run
from oracle_app.intelligence.network import NetworkError, public_address, validate_url
from oracle_app.intelligence.registry import ModuleInput
from oracle_app.intelligence.scope import domain_name, require_url_scope
from oracle_app.main import create_app

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
async def client(tmp_path: Path):
    last_run.clear()
    url = f"sqlite+aiosqlite:///{(tmp_path / 'intelligence.db').as_posix()}"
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
    last_run.clear()


def test_public_address_and_url_validation():
    for address in ("127.0.0.1", "10.0.0.1", "169.254.169.254", "::1", "224.0.0.1"):
        assert not public_address(address)
    assert public_address("8.8.8.8")
    for url in ("file:///etc/passwd", "https://user@example.com", "http://example.com:8080"):
        with pytest.raises(NetworkError):
            validate_url(url)
    with pytest.raises(ValueError):
        require_url_scope("https://example.com/Allowed", "https://example.com/allowed")
    assert domain_name("EXAMPLE.com") == "example.com"


async def test_email_checks_disposable_domains_and_dkim(monkeypatch):
    async def dns_records(name, types):
        return {kind: ['"v=spf1 -all"'] if kind == "TXT" else [] for kind in types}

    monkeypatch.setattr(modules, "dns_records", dns_records)
    result = await modules.email(
        ModuleInput(target="test@mailinator.com", selector="default"),
        "test@mailinator.com",
    )
    assert result.findings["disposable_domain_match"] is True
    assert result.findings["spf"] == ['"v=spf1 -all"']
    assert result.findings["dkim"]["TXT"]


async def create_case(client, scope="example.com"):
    response = await client.post("/api/v1/cases", json={"title": "Проверка", "scope": scope})
    assert response.status_code == 201
    return "/api/v1/cases/" + response.json()["id"]


async def test_registry_scope_and_disabled_module(client):
    path = await create_case(client)
    modules = (await client.get("/api/v1/intelligence/modules")).json()
    assert {module["name"] for module in modules} == {
        "domain",
        "email",
        "ip",
        "website",
        "username",
        "github",
        "threat",
        "image",
        "document",
    }
    response = await client.post(path + "/intelligence/domain", json={"target": "other.example"})
    assert response.status_code == 422
    assert (
        await client.patch("/api/v1/intelligence/modules/domain", json={"enabled": False})
    ).status_code == 200
    assert (
        await client.post(path + "/intelligence/domain", json={"target": "example.com"})
    ).status_code == 409


async def test_file_analysis_history_and_duplicates(client):
    path = await create_case(client)
    image = io.BytesIO()
    Image.new("RGB", (12, 10), "red").save(image, format="PNG")
    response = await client.post(
        path + "/intelligence/image/file?filename=test.png", content=image.getvalue()
    )
    assert response.status_code == 200, response.text
    result = response.json()["result"]["findings"]
    assert result["width"] == 12 and len(result["sha256"]) == 64
    last_run.clear()
    response = await client.post(
        path + "/intelligence/image/file?filename=test.png", content=image.getvalue()
    )
    assert response.status_code == 200
    assert len(response.json()["result"]["findings"]["duplicate_observations"]) == 1
    assert len((await client.get(path + "/observations")).json()) == 2
    assert (
        await client.post(
            path + "/intelligence/document/file?filename=..%2Ftest.txt", content=b"text"
        )
    ).status_code == 422


async def test_document_and_rate_limit(client):
    path = await create_case(client)
    response = await client.post(
        path + "/intelligence/document/file?filename=report.txt",
        content="Проверка https://example.com".encode(),
    )
    assert response.status_code == 200, response.text
    assert "https://example.com" in response.json()["result"]["findings"]["indicators"]
    response = await client.post(
        path + "/intelligence/document/file?filename=report.txt", content=b"text"
    )
    assert response.status_code == 429


async def test_threat_hash_is_local_and_scoped(client):
    digest = "a" * 64
    path = await create_case(client, digest)
    response = await client.post(path + "/intelligence/threat", json={"target": digest})
    assert response.status_code == 200
    assert response.json()["result"]["findings"]["algorithm"] == "SHA-256"
    other = await create_case(client)
    assert (await client.get(other + "/observations")).json() == []


async def test_module_configuration_is_validated_and_persisted(client):
    url = "/api/v1/intelligence/modules/email"
    response = await client.patch(url, json={"timeout_seconds": 12, "rate_limit_seconds": 4})
    assert response.status_code == 200
    assert response.json()["timeout_seconds"] == 12
    assert (await client.patch(url, json={"timeout_seconds": 0})).status_code == 422
    modules = (await client.get("/api/v1/intelligence/modules")).json()
    email = next(item for item in modules if item["name"] == "email")
    assert email["rate_limit_seconds"] == 4


async def test_document_search_uses_unicode(client):
    path = await create_case(client)
    response = await client.post(
        path + "/intelligence/document/file?filename=report.txt",
        content="Публичный источник".encode(),
    )
    assert response.status_code == 200
    results = await client.get(path + "/observations", params={"q": "Публичный"})
    assert len(results.json()) == 1


def test_archive_and_image_limits():
    import zipfile

    from oracle_app.intelligence.files import check_archive, image_result

    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("word/vbaProject.bin", b"macro")
    with pytest.raises(ValueError):
        check_archive(content.getvalue())
    with pytest.raises(ValueError):
        image_result(b"%!PS-Adobe-3.0", "image.eps")
