import ipaddress
import re

from oracle_app.intelligence.network import NetworkError, validate_url


def domain_name(value: str) -> str:
    try:
        domain = value.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as error:
        raise ValueError("Некорректное доменное имя") from error
    if domain.endswith(
        (
            ".local",
            ".localhost",
            ".internal",
            ".lan",
            ".home",
            ".arpa",
            ".test",
            ".invalid",
            ".example",
        )
    ):
        raise ValueError("Локальные и служебные домены запрещены")
    if (
        len(domain) > 253
        or "." not in domain
        or any(
            not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
            for part in domain.split(".")
        )
    ):
        raise ValueError("Некорректное доменное имя")
    try:
        ipaddress.ip_address(domain)
    except ValueError:
        return domain
    raise ValueError("Ожидается доменное имя")


def require_scope(scope: str, target: str):
    # Каждая строка области разрешает только указанную цель.
    allowed = {line.strip().casefold() for line in scope.splitlines() if line.strip()}
    if target.strip().casefold() not in allowed:
        raise ValueError("Цель отсутствует в разрешённой области дела")


def require_url_scope(scope: str, value: str):
    try:
        url = validate_url(value)
    except NetworkError as error:
        raise ValueError(str(error)) from error
    lines = {line.strip() for line in scope.splitlines() if line.strip()}
    hosts = {line.casefold() for line in lines if "://" not in line}
    urls = set()
    for line in lines:
        if "://" in line:
            try:
                urls.add(str(validate_url(line)))
            except NetworkError:
                continue
    if str(url) not in urls and url.host.casefold() not in hosts:
        raise ValueError("URL или его узел отсутствует в разрешённой области дела")
