import asyncio
import base64
import ipaddress
import json
import re
import tomllib
from html.parser import HTMLParser
from urllib.parse import urljoin

import dns.asyncresolver
import dns.exception
import dns.resolver
from disposable_email_domains import blocklist

from oracle_app.intelligence.network import NetworkError, PublicHttp, public_address, validate_url
from oracle_app.intelligence.progress import report_progress
from oracle_app.intelligence.registry import Module, ModuleInput, ModuleResult, Registry
from oracle_app.intelligence.scope import domain_name, require_scope, require_url_scope

http = PublicHttp()


async def fetch_json(url: str, limit: int = 1_000_000):
    response = await http.get(url, limit)
    if response.status != 200:
        raise NetworkError(f"Источник вернул HTTP {response.status}")
    try:
        return json.loads(response.body)
    except (ValueError, UnicodeError) as error:
        raise NetworkError("Источник вернул некорректный JSON") from error


def public_rdap(data: dict) -> dict:
    fields = (
        "objectClassName",
        "handle",
        "name",
        "ldhName",
        "startAddress",
        "endAddress",
        "ipVersion",
        "country",
        "status",
        "events",
        "port43",
        "cidr0_cidrs",
        "arin_originas0_originautnums",
    )
    result = {key: data[key] for key in fields if key in data}
    result["nameservers"] = [
        entry.get("ldhName")
        for entry in data.get("nameservers", [])
        if isinstance(entry, dict) and entry.get("ldhName")
    ]
    return result


async def rdap_lookup(path: str):
    url = "https://rdap.org/" + path
    trusted = {
        "rdap.org",
        "rdap.verisign.com",
        "rdap.publicinterestregistry.org",
        "rdap.arin.net",
        "rdap.db.ripe.net",
        "rdap.apnic.net",
        "rdap.lacnic.net",
        "rdap.afrinic.net",
    }
    for _ in range(4):
        parsed = validate_url(url)
        if parsed.scheme != "https" or parsed.host not in trusted:
            raise NetworkError("Перенаправление RDAP на неизвестный узел запрещено")
        response = await http.get(str(parsed))
        if response.status in (301, 302, 303, 307, 308) and response.headers.get("location"):
            url = urljoin(url, response.headers["location"])
            continue
        if response.status != 200:
            raise NetworkError(f"RDAP вернул HTTP {response.status}")
        try:
            return public_rdap(json.loads(response.body))
        except (ValueError, UnicodeError, TypeError, AttributeError) as error:
            raise NetworkError("RDAP вернул некорректный JSON") from error
    raise NetworkError("Слишком много перенаправлений RDAP")


async def dns_records(name: str, types: tuple[str, ...]) -> dict:
    async def lookup(record_type: str):
        try:
            answer = await dns.asyncresolver.resolve(name, record_type, lifetime=4, search=False)
            values = [str(record) for record in answer][:100]
            if record_type in {"A", "AAAA"}:
                values = [value for value in values if public_address(value)]
            return record_type, values
        except dns.resolver.NXDOMAIN, dns.resolver.NoAnswer:
            return record_type, []
        except dns.exception.DNSException:
            return record_type, {"error": "DNS не ответил"}

    return dict(await asyncio.gather(*(lookup(kind) for kind in types)))


async def domain(data: ModuleInput, scope: str) -> ModuleResult:
    name = domain_name(data.target)
    require_scope(scope, name)
    await report_progress("Проверка записей DNS")
    records = await dns_records(name, ("A", "AAAA", "MX", "NS", "TXT", "CNAME"))
    findings = {"dns": records}
    try:
        await report_progress("Проверка регистрационных данных RDAP")
        findings["rdap"] = await rdap_lookup("domain/" + name)
    except NetworkError as error:
        findings["rdap_error"] = str(error)
    try:
        await report_progress("Проверка журналов сертификатов")
        ct = await fetch_json("https://crt.sh/?q=%25." + name + "&output=json", 4_000_000)
        findings["transparency"] = list(
            dict.fromkeys(
                item["name_value"]
                for item in ct
                if isinstance(item, dict) and isinstance(item.get("name_value"), str)
            )
        )[:100]
    except NetworkError as error:
        findings["transparency_error"] = str(error)
    return ModuleResult(
        summary="DNS и регистрационные сведения домена",
        findings=findings,
        sources=[
            "https://rdap.org/domain/" + name,
            "https://crt.sh/?q=%25." + name + "&output=json",
        ],
    )


async def email(data: ModuleInput, scope: str) -> ModuleResult:
    address = data.target.strip()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+", address):
        raise ValueError("Некорректный адрес email")
    local, raw_domain = address.rsplit("@", 1)
    if (
        len(local) > 64
        or len(address) > 254
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
    ):
        raise ValueError("Некорректный адрес email")
    name = domain_name(raw_domain)
    require_scope(scope, address)
    await report_progress("Проверка обратного DNS")
    selector = data.selector
    if selector and not re.fullmatch(r"[a-zA-Z0-9_-]{1,63}", selector):
        raise ValueError("Некорректный селектор DKIM")
    await report_progress("Проверка почтовых записей DNS")
    records = await dns_records(name, ("MX", "TXT"))
    dmarc = await dns_records("_dmarc." + name, ("TXT",))
    dkim = await dns_records(selector + "._domainkey." + name, ("TXT",)) if selector else {}
    return ModuleResult(
        summary="Публичная почтовая конфигурация",
        findings={
            "address": local + "@" + name,
            "disposable_domain_match": any(
                ".".join(name.split(".")[index:]) in blocklist
                for index in range(len(name.split(".")) - 1)
            ),
            "domain": name,
            "dns": records,
            "dmarc": dmarc,
            "spf": [
                record for record in records.get("TXT", []) if record.lower().startswith('"v=spf1')
            ]
            if isinstance(records.get("TXT"), list)
            else [],
            "dkim": dkim,
        },
        limitations=[
            "Наличие DNS-записей не подтверждает существование почтового ящика.",
            "Список временных доменов неполон; совпадение требует проверки.",
        ],
    )


async def ip(data: ModuleInput, scope: str) -> ModuleResult:
    try:
        address = str(ipaddress.ip_address(data.target))
    except ValueError as error:
        raise ValueError("Некорректный IP-адрес") from error
    if not public_address(address):
        raise ValueError("Непубличные IP-адреса запрещены")
    require_scope(scope, address)
    try:
        answer = await dns.asyncresolver.resolve_address(address, lifetime=4)
        reverse = [str(record) for record in answer]
    except dns.exception.DNSException:
        reverse = []
    await report_progress("Проверка регистрационных данных сети")
    rdap = await rdap_lookup("ip/" + address)
    return ModuleResult(
        summary="Обратный DNS и регистрация сети",
        findings={
            "ip": address,
            "reverse_dns": reverse,
            "rdap": rdap,
        },
        sources=["https://rdap.org/ip/" + address],
        limitations=["Страна регистрации сети не определяет физический адрес человека."],
    )


class MetadataParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.metadata: dict[str, str] = {}
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "meta":
            key = values.get("property") or values.get("name")
            if key and values.get("content") and len(self.metadata) < 50:
                self.metadata[key[:100]] = values["content"][:500]

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.metadata["title"] = data.strip()[:500]


async def website(data: ModuleInput, scope: str) -> ModuleResult:
    require_url_scope(scope, data.target)
    url = validate_url(data.target)
    await report_progress("Загрузка страницы и проверка TLS")
    response = await http.get(str(url))
    parser = MetadataParser()
    if "html" in response.headers.get("content-type", ""):
        parser.feed(response.body.decode("utf-8", errors="replace"))
    headers = {
        key: value
        for key, value in response.headers.items()
        if key
        in {
            "server",
            "content-type",
            "location",
            "strict-transport-security",
            "content-security-policy",
            "x-content-type-options",
            "x-frame-options",
            "referrer-policy",
            "permissions-policy",
            "x-powered-by",
        }
    }
    auxiliary = {}
    await report_progress("Проверка robots.txt и sitemap.xml")
    for path in ("/robots.txt", "/sitemap.xml"):
        try:
            auxiliary_url = str(url.copy_with(path=path, query=None))
            require_url_scope(scope, auxiliary_url)
            item = await http.get(auxiliary_url, 200_000)
            auxiliary[path] = {
                "status": item.status,
                "content": item.body.decode("utf-8", "replace")[:50000]
                if item.status == 200
                else "",
            }
        except (NetworkError, ValueError) as error:
            auxiliary[path] = {"error": str(error)}
    return ModuleResult(
        summary="HTTP и публичные метаданные сайта",
        findings={
            "status": response.status,
            "headers": headers,
            "certificate": response.certificate,
            "metadata": parser.metadata,
            "public_files": auxiliary,
            "technologies": [headers[key] for key in ("server", "x-powered-by") if key in headers],
        },
        sources=[str(url)],
        limitations=[
            "Перенаправления не выполняются автоматически.",
            "Заголовки могут быть изменены владельцем сайта.",
        ],
    )


async def username(data: ModuleInput, scope: str) -> ModuleResult:
    require_scope(scope, data.target)
    if not data.urls:
        raise ValueError("Укажите предоставленные ссылки на публичные профили")
    for value in data.urls:
        require_url_scope(scope, value)
    profiles = []
    await report_progress("Проверка предоставленных профилей")
    for value in data.urls:
        response = await http.get(value, 300_000)
        parser = MetadataParser()
        if "html" in response.headers.get("content-type", ""):
            parser.feed(response.body.decode("utf-8", "replace"))
        profiles.append(
            {
                "url": value,
                "status": response.status,
                "metadata": parser.metadata,
                "verification": "unverified",
            }
        )
    return ModuleResult(
        summary="Проверка предоставленных публичных профилей",
        findings={"username": data.target, "profiles": profiles},
        sources=data.urls,
        limitations=["Совпадение имени не подтверждает принадлежность одному человеку."],
    )


async def repository_dependencies(base: str) -> dict:
    findings = {}
    for filename in ("package.json", "requirements.txt", "pyproject.toml"):
        try:
            response = await http.get(base + "/contents/" + filename, 300_000)
            if response.status == 404:
                continue
            if response.status != 200:
                findings[filename] = {"error": f"HTTP {response.status}"}
                continue
            body = json.loads(response.body)
            if body.get("encoding") != "base64" or body.get("size", 0) > 200_000:
                findings[filename] = {"error": "Файл превышает лимит или имеет иной формат"}
                continue
            text = base64.b64decode(body["content"]).decode("utf-8")
            if filename == "package.json":
                package = json.loads(text)
                findings[filename] = {
                    key: dict(list(package.get(key, {}).items())[:100])
                    for key in ("dependencies", "devDependencies")
                }
            elif filename == "pyproject.toml":
                project = tomllib.loads(text).get("project", {})
                findings[filename] = project.get("dependencies", [])[:100]
            else:
                findings[filename] = [
                    line.strip()[:200]
                    for line in text.splitlines()
                    if line.strip() and not line.startswith("#")
                ][:100]
        except (NetworkError, ValueError, KeyError, TypeError, UnicodeError) as error:
            findings[filename] = {"error": str(error)}
    return findings


async def github(data: ModuleInput, scope: str) -> ModuleResult:
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", data.target) or ".." in data.target:
        raise ValueError("Ожидается owner/repository")
    require_scope(scope, data.target)
    base = "https://api.github.com/repos/" + data.target
    await report_progress("Загрузка данных репозитория")
    repo = await fetch_json(base)
    if repo.get("private"):
        raise NetworkError("Доступны только публичные репозитории")
    languages = await fetch_json(base + "/languages")
    try:
        commits = await fetch_json(base + "/commits?per_page=5")
    except NetworkError:
        commits = []
    await report_progress("Проверка файлов зависимостей")
    dependencies = await repository_dependencies(base)
    return ModuleResult(
        summary="Метаданные публичного репозитория",
        findings={
            "repository": {
                key: repo.get(key)
                for key in (
                    "full_name",
                    "description",
                    "html_url",
                    "created_at",
                    "pushed_at",
                    "default_branch",
                    "license",
                    "owner",
                    "topics",
                )
            },
            "languages": languages,
            "dependencies": dependencies,
            "recent_commits": [
                {"sha": item["sha"], "url": item.get("html_url")} for item in commits[:5]
            ],
        },
        sources=[base],
        limitations=["API GitHub ограничивает частоту запросов без токена."],
    )


async def threat(data: ModuleInput, scope: str) -> ModuleResult:
    target = data.target.upper()
    require_scope(scope, target)
    await report_progress("Проверка идентификатора угрозы")
    if not re.fullmatch(r"CVE-\d{4}-\d{4,}", target):
        if re.fullmatch(r"(?:[a-fA-F0-9]{32}|[a-fA-F0-9]{40}|[a-fA-F0-9]{64})", data.target):
            return ModuleResult(
                summary="Классификация хеша",
                findings={
                    "hash": data.target.lower(),
                    "algorithm": {32: "MD5", 40: "SHA-1", 64: "SHA-256"}[len(data.target)],
                },
                limitations=["Хеш не проверен по внешним базам репутации."],
            )
        raise ValueError("Ожидается CVE или хеш MD5, SHA-1, SHA-256")
    nvd_url = "https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=" + target
    cisa_url = "https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json"
    findings = {}
    try:
        await report_progress("Запрос NVD")
        nvd = await fetch_json(nvd_url)
        findings["nvd"] = nvd.get("vulnerabilities", [])
    except NetworkError as error:
        findings["nvd_error"] = str(error)
    try:
        await report_progress("Запрос каталога CISA KEV")
        catalog = await fetch_json(cisa_url, 12_000_000)
        findings["cisa_kev"] = [
            entry for entry in catalog.get("vulnerabilities", []) if entry.get("cveID") == target
        ]
    except NetworkError as error:
        findings["cisa_error"] = str(error)
    if "nvd_error" in findings and "cisa_error" in findings:
        raise NetworkError("NVD и CISA KEV недоступны")
    return ModuleResult(
        summary="Проверка CVE в NVD и CISA KEV", findings=findings, sources=[nvd_url, cisa_url]
    )


def create_registry() -> Registry:
    registry = Registry()
    for module in (
        Module("domain", "Домены", "DNS и RDAP", ("domain", "subdomain"), ("dns", "http"), domain),
        Module("email", "Email", "MX, SPF, DMARC и DKIM", ("email",), ("dns",), email),
        Module("ip", "IP", "Обратный DNS и RDAP", ("ip",), ("dns", "http"), ip),
        Module(
            "website", "Сайты", "HTTP, TLS и публичные метаданные", ("url",), ("http",), website
        ),
        Module(
            "username",
            "Публичные профили",
            "Проверка предоставленных ссылок",
            ("username",),
            ("http",),
            username,
        ),
        Module(
            "github",
            "GitHub",
            "Публичные метаданные репозитория",
            ("github_repository",),
            ("http",),
            github,
        ),
        Module(
            "threat",
            "Угрозы",
            "CVE в NVD и CISA KEV, классификация хешей",
            ("cve", "file_hash"),
            ("http",),
            threat,
        ),
        Module(
            "image",
            "Изображения",
            "Технические метаданные и хеши",
            ("image",),
            ("file",),
            file=True,
        ),
        Module(
            "document",
            "Документы",
            "Извлечение текста и метаданных",
            ("document",),
            ("file",),
            file=True,
        ),
    ):
        registry.register(module)
    return registry
