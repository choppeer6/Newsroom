import asyncio

import httpx

from app.core import proxy as proxy_module
from app.core.config import Settings
from app.core.proxy import create_async_client, normalize_proxy, resolve_outbound_proxy

TAVILY_URL = "https://api.tavily.com/search"


def make_settings(**overrides) -> Settings:
    values = {"_env_file": None, "search_api_key": "tvly-test"}
    values.update(overrides)
    return Settings(**values)


def test_normalize_proxy_adds_scheme_and_rejects_invalid_values():
    assert normalize_proxy("127.0.0.1:7890") == "http://127.0.0.1:7890"
    assert normalize_proxy(" http://127.0.0.1:7890 ") == "http://127.0.0.1:7890"
    assert normalize_proxy("socks5://127.0.0.1:1080") == "socks5://127.0.0.1:1080"
    assert normalize_proxy(None) is None
    assert normalize_proxy("   ") is None
    assert normalize_proxy("ftp://127.0.0.1:21") is None
    assert normalize_proxy("http://") is None


def test_explicit_outbound_proxy_wins_over_system_proxy(monkeypatch):
    monkeypatch.setattr(
        proxy_module, "getproxies", lambda: {"https": "http://system:1"}
    )

    explicit = make_settings(outbound_proxy="http://explicit:7890")
    assert resolve_outbound_proxy(explicit, TAVILY_URL) == "http://explicit:7890"

    blank = make_settings(outbound_proxy="   ")
    assert blank.outbound_proxy is None
    assert resolve_outbound_proxy(blank, TAVILY_URL) == "http://system:1"


def test_invalid_explicit_proxy_falls_back_to_system_proxy(monkeypatch):
    monkeypatch.setattr(
        proxy_module, "getproxies", lambda: {"https": "http://system:1"}
    )
    settings = make_settings(outbound_proxy="ftp://bad:21")

    assert resolve_outbound_proxy(settings, TAVILY_URL) == "http://system:1"


def test_system_proxy_is_ignored_for_no_proxy_hosts(monkeypatch):
    monkeypatch.setattr(
        proxy_module,
        "getproxies",
        lambda: {"https": "http://system:1", "no": "deepseek.com,.internal"},
    )
    settings = make_settings()

    assert (
        resolve_outbound_proxy(settings, "https://api.deepseek.com/chat/completions")
        is None
    )
    assert resolve_outbound_proxy(settings, "https://sub.internal/v1") is None
    assert resolve_outbound_proxy(settings, TAVILY_URL) == "http://system:1"


def test_no_proxy_entry_with_port_only_matches_that_port(monkeypatch):
    monkeypatch.setattr(
        proxy_module,
        "getproxies",
        lambda: {"https": "http://system:1", "no": "api.tavily.com:8443"},
    )
    settings = make_settings()

    assert resolve_outbound_proxy(settings, TAVILY_URL) == "http://system:1"
    assert (
        resolve_outbound_proxy(settings, "https://api.tavily.com:8443/search") is None
    )


def test_direct_connection_when_no_proxy_is_configured(monkeypatch):
    monkeypatch.setattr(proxy_module, "getproxies", lambda: {})
    settings = make_settings()

    assert resolve_outbound_proxy(settings, TAVILY_URL) is None


def test_injected_transport_skips_proxy_resolution(monkeypatch):
    def fail():
        raise AssertionError("proxy lookup should be skipped for injected transports")

    monkeypatch.setattr(proxy_module, "getproxies", fail)
    settings = make_settings()

    async def run() -> int:
        async with create_async_client(
            settings,
            TAVILY_URL,
            timeout=5,
            transport=httpx.MockTransport(lambda request: httpx.Response(200)),
        ) as client:
            response = await client.get(TAVILY_URL)
            return response.status_code

    assert asyncio.run(run()) == 200


def test_invalid_system_proxy_does_not_break_client_creation(monkeypatch):
    monkeypatch.setattr(proxy_module, "getproxies", lambda: {"https": "ftp://bad:21"})
    settings = make_settings()

    async def run():
        async with create_async_client(settings, TAVILY_URL, timeout=5) as client:
            return client

    client = asyncio.run(run())
    assert client is not None
