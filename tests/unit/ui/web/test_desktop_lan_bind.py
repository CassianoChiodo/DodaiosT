"""Desktop listeners keep the WebView on loopback and require a key for LAN."""

from __future__ import annotations

import asyncio
import socket
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from dodaios.core import control_key
from dodaios.ui.desktop_boot import BackendBoot
from dodaios.ui.web import fast_bootstrap, launcher


@pytest.fixture(autouse=True)
def clean_bind_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DODAIOS_BIND_HOST", raising=False)
    monkeypatch.delenv("JARVIS_BIND_HOST", raising=False)


@pytest.mark.parametrize(
    ("env", "host"),
    [
        ({}, "127.0.0.1"),
        ({"JARVIS_BIND_HOST": "192.168.1.20"}, "192.168.1.20"),
        (
            {"DODAIOS_BIND_HOST": " 0.0.0.0 ", "JARVIS_BIND_HOST": "127.0.0.1"},
            "0.0.0.0",  # noqa: S104 — no socket is opened
        ),
    ],
)
def test_classic_desktop_configures_listener(monkeypatch, env, host) -> None:
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(control_key, "get_control_key", lambda: "jctl_test_key")
    serve = AsyncMock()
    monkeypatch.setattr(fast_bootstrap.FastBootstrap, "serve", serve)
    app = SimpleNamespace(
        cfg=SimpleNamespace(ui=SimpleNamespace(admin_api_port=47821, dev_mode=False)),
        session_token="",
    )
    boot = BackendBoot(app)
    boot._prebound_bootstrap = None  # noqa: SLF001
    with asyncio.Runner() as runner:
        boot.loop = runner.get_loop()
        boot.bind_bootstrap()
    serve.assert_awaited_once_with(host, 47821)


def test_fast_desktop_refuses_lan_before_binding_without_key(monkeypatch) -> None:
    monkeypatch.setenv("DODAIOS_BIND_HOST", "192.168.1.20")
    monkeypatch.setattr(control_key, "get_control_key", lambda: None)
    serve = AsyncMock()
    monkeypatch.setattr(fast_bootstrap.FastBootstrap, "serve", serve)
    holder = {}
    ready = SimpleNamespace(set=lambda: None)

    launcher._desktop_backend_main(SimpleNamespace(dev=False), 47821, "", holder, ready)  # noqa: SLF001

    assert "without a control key" in str(holder["err"])
    serve.assert_not_awaited()


@pytest.mark.asyncio
async def test_explicit_ipv6_bind_keeps_ipv4_health_and_recovers_after_rebind() -> None:
    try:
        with socket.create_server(("::1", 0), family=socket.AF_INET6):
            pass  # Check IPv6 availability without making the service network-accessible.
    except OSError:
        pytest.skip("IPv6 loopback is unavailable")
    bootstrap = fast_bootstrap.FastBootstrap()
    await bootstrap.serve("::1", 0, supervise=False)
    try:
        port = bootstrap._port  # noqa: SLF001
        async with httpx.AsyncClient(trust_env=False) as client:
            for _ in range(2):
                for host in ("127.0.0.1", "[::1]"):
                    response = await client.get(f"http://{host}:{port}/api/health")
                    assert response.status_code == 200
                await bootstrap._rebind()  # noqa: SLF001
    finally:
        await bootstrap.stop()
