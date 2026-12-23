import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx


class NetworkError(Exception):
    pass


@dataclass
class FetchResult:
    status: int
    headers: dict[str, str]
    body: bytes
    certificate: dict


def public_address(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
        return address.is_global and not address.is_multicast and not address.is_reserved
    except ValueError:
        return False


def validate_url(value: str) -> httpx.URL:
    try:
        url = httpx.URL(value)
        parsed = urlsplit(value)
        if (
            url.scheme not in {"http", "https"}
            or not url.host
            or parsed.username is not None
            or parsed.password is not None
            or url.port not in (None, 80 if url.scheme == "http" else 443)
            or parsed.fragment
        ):
            raise ValueError
        return url
    except (ValueError, httpx.InvalidURL) as error:
        raise NetworkError("Недопустимый HTTP(S) URL") from error


async def resolve_public(host: str) -> str:
    try:
        answers = await asyncio.wait_for(
            asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM), timeout=5
        )
    except (OSError, TimeoutError) as error:
        raise NetworkError("Не удалось разрешить имя узла") from error
    addresses = list(dict.fromkeys(answer[4][0] for answer in answers))
    if not addresses or not all(public_address(address) for address in addresses):
        raise NetworkError("Непубличные сетевые адреса запрещены")
    return addresses[0]


class PublicHttp:
    async def get(self, value: str, max_bytes: int = 1_000_000) -> FetchResult:
        url = validate_url(value)
        address = await resolve_public(url.host)
        # Соединение закреплено за проверенным IP, TLS проверяет исходное имя.
        pinned = url.copy_with(host=address)
        headers = {
            "Host": url.netloc.decode("ascii"),
            "User-Agent": "ORACLE/0.3",
            "Accept-Encoding": "identity",
            "Accept": "*/*",
        }
        try:
            async with httpx.AsyncClient(
                trust_env=False, follow_redirects=False, timeout=10
            ) as client:
                async with client.stream(
                    "GET", pinned, headers=headers, extensions={"sni_hostname": url.host}
                ) as response:
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise NetworkError("Сжатый ответ источника не поддерживается")
                    body = bytearray()
                    async for chunk in response.aiter_raw():
                        body.extend(chunk)
                        if len(body) > max_bytes:
                            raise NetworkError("Ответ источника превышает лимит")
                    stream = response.extensions.get("network_stream")
                    tls = stream.get_extra_info("ssl_object") if stream else None
                    certificate = tls.getpeercert() if tls else {}
                    return FetchResult(
                        response.status_code, dict(response.headers), bytes(body), certificate or {}
                    )
        except httpx.HTTPError as error:
            raise NetworkError("Источник недоступен или отклонил соединение") from error
