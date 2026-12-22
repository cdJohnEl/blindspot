"""SSRF-safe HTTPS client for user-supplied endpoints.

The host is resolved once, every returned address must be public, and the connection is pinned
to that address (with the original Host header and SNI), which closes the DNS-rebinding gap
between checking a name and connecting to it.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
from urllib.parse import urlsplit

import httpx

MAX_BYTES = 64 * 1024
TIMEOUT_S = 8.0
ALLOWED_PORTS = {443, 8443}


class UnsafeURL(ValueError):
    pass


def is_public(addr: str) -> bool:
    ip = ipaddress.ip_address(addr.split("%")[0])
    if isinstance(ip, ipaddress.IPv6Address):
        inner = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if inner is not None:
            return is_public(str(inner))
        if ip in ipaddress.ip_network("64:ff9b::/96"):   # NAT64 embeds an IPv4 address
            return is_public(str(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)))
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


async def _resolve(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(i[4][0] for i in infos))


async def validate(url: str, resolve=_resolve) -> tuple[str, str, int]:
    """Return (pinned_ip, host, port) or raise UnsafeURL."""
    try:
        parts = urlsplit(url)
        port = parts.port or 443
    except ValueError as e:
        raise UnsafeURL("That URL can't be parsed.") from e
    host = (parts.hostname or "").rstrip(".").lower()
    if parts.scheme != "https":
        raise UnsafeURL("Use an https:// URL.")
    if not host or parts.username or parts.password:
        raise UnsafeURL("The URL needs a hostname and can't contain credentials.")
    if port not in ALLOWED_PORTS:
        raise UnsafeURL("Only ports 443 and 8443 are allowed.")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise UnsafeURL("That host is private. Use a publicly reachable endpoint.")
    try:
        addrs = await asyncio.wait_for(resolve(host, port), 5)
    except (OSError, UnicodeError, asyncio.TimeoutError) as e:
        raise UnsafeURL("That hostname doesn't resolve.") from e
    if not addrs or not all(is_public(a) for a in addrs):
        raise UnsafeURL("That host resolves to a private or reserved address.")
    return addrs[0], host, port


async def post_json(url: str, payload: dict, headers: dict | None = None, *, resolve=_resolve, transport=None):
    """POST JSON with an 8 s total budget, no redirects, no proxies and a 64 KB cap each way."""
    body = json.dumps(payload).encode()
    if len(body) > MAX_BYTES:
        raise UnsafeURL("The request is larger than 64 KB.")

    async def go():
        ip, host, port = await validate(url, resolve)
        parts = urlsplit(url)
        literal = f"[{ip}]" if ":" in ip else ip
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        hdrs = {k: v for k, v in (headers or {}).items() if k.lower() not in ("host", "content-length", "transfer-encoding")}
        hdrs |= {"Host": host if port == 443 else f"{host}:{port}", "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=TIMEOUT_S, follow_redirects=False, trust_env=False, transport=transport) as client:
            req = client.build_request("POST", f"https://{literal}:{port}{path}", content=body, headers=hdrs,
                                       extensions={"sni_hostname": host})
            res = await client.send(req, stream=True)
            try:
                if res.status_code >= 300:
                    raise RuntimeError(f"The endpoint returned HTTP {res.status_code}.")
                chunks, size = [], 0
                async for chunk in res.aiter_bytes():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise RuntimeError("The response is larger than 64 KB.")
                    chunks.append(chunk)
            finally:
                await res.aclose()
        return json.loads(b"".join(chunks))

    return await asyncio.wait_for(go(), TIMEOUT_S)
