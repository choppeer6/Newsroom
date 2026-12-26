"""Outbound proxy resolution shared by the LLM and search HTTP clients.

Both clients build their httpx client with ``trust_env=False`` so a malformed
local ``HTTP_PROXY`` cannot break API calls. That also means httpx never picks
up a proxy on its own, which leaves hosted APIs (e.g. Tavily) unreachable in
networks that only allow outbound traffic through a proxy. Resolve the proxy
explicitly instead:

1. ``OUTBOUND_PROXY`` setting (from ``.env``) when configured;
2. otherwise standard proxy environment variables and the system proxy
   (on Windows read from the registry), honoring ``NO_PROXY``.

Injected test transports always connect directly and bypass proxy resolution.
"""

from __future__ import annotations

import logging
from urllib.parse import urlsplit
from urllib.request import getproxies

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)

_SUPPORTED_SCHEMES = {"http", "https", "socks5", "socks5h"}
_DEFAULT_PORTS = {"http": 80, "https": 443}


def normalize_proxy(value: str | None) -> str | None:
    if value is None:
        return None
    candidate = value.strip()
    if not candidate:
        return None
    if "://" not in candidate:
        candidate = f"http://{candidate}"
    scheme, _, remainder = candidate.partition("://")
    if scheme.lower() not in _SUPPORTED_SCHEMES or not remainder:
        return None
    return candidate


def _host_matches(host: str, pattern: str) -> bool:
    host = host.lower().rstrip(".")
    pattern = pattern.strip().lower().lstrip("*").lstrip(".")
    if not pattern:
        return False
    return host == pattern or host.endswith(f".{pattern}")


def _bypasses_proxy(url: str, no_proxy: str | None) -> bool:
    if not no_proxy:
        return False
    target = urlsplit(url)
    host = (target.hostname or "").lower()
    if not host:
        return False
    port = target.port or _DEFAULT_PORTS.get(target.scheme.lower(), 0)
    for raw in no_proxy.split(","):
        pattern = raw.strip()
        if not pattern:
            continue
        if pattern == "*":
            return True
        name, separator, raw_port = pattern.rpartition(":")
        if separator and raw_port.isdigit():
            if int(raw_port) == port and _host_matches(host, name):
                return True
            continue
        if _host_matches(host, pattern):
            return True
    return False


def resolve_outbound_proxy(settings: Settings, url: str) -> str | None:
    """Return the proxy URL to use for ``url``, or None for a direct connection."""

    explicit = (
        normalize_proxy(settings.outbound_proxy.get_secret_value())
        if settings.outbound_proxy is not None
        else None
    )
    if settings.outbound_proxy is not None and explicit is None:
        logger.warning("OUTBOUND_PROXY is not a valid proxy URL; ignoring it")
    if explicit is not None:
        return explicit

    try:
        proxies = getproxies()
    except Exception:  # pragma: no cover - platform lookup may fail
        proxies = {}
    no_proxy = proxies.get("no") or proxies.get("no_proxy")
    if _bypasses_proxy(url, no_proxy):
        return None
    for scheme in ("https", "http", "all"):
        proxy = normalize_proxy(proxies.get(scheme))
        if proxy is not None:
            return proxy
    return None


def create_async_client(
    settings: Settings,
    url: str,
    *,
    timeout: float,
    transport: httpx.AsyncBaseTransport | None = None,
) -> httpx.AsyncClient:
    """Build an httpx client that routes through the resolved outbound proxy."""

    if transport is None:
        proxy = resolve_outbound_proxy(settings, url)
        if proxy is not None:
            try:
                return httpx.AsyncClient(timeout=timeout, trust_env=False, proxy=proxy)
            except (ValueError, TypeError):
                logger.warning("outbound proxy URL is invalid; using a direct connection")
    return httpx.AsyncClient(timeout=timeout, transport=transport, trust_env=False)
