"""Admin listener configuration shared by desktop and headless launchers."""

from __future__ import annotations

import ipaddress
import os

from dodaios.core.env_prefix import accepted_names

DEFAULT_BIND_HOST = "127.0.0.1"
BIND_HOST_SCOPE_KEY = "dodaios.bind_host"


def configured_bind_host() -> str:
    for name in accepted_names("JARVIS_BIND_HOST"):
        if host := os.environ.get(name, "").strip():
            return host
    return DEFAULT_BIND_HOST


def is_loopback_bind(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False  # A DNS name is never assumed to resolve to loopback.


def checked_bind_host(*, desktop: bool = False) -> str:
    """Read and validate the listener configuration."""
    host = configured_bind_host()
    check_bind_host(host, desktop=desktop)
    return host


def check_bind_host(host: str, *, desktop: bool = False) -> None:
    """Refuse network binds without a key and public desktop bind addresses."""
    if not is_loopback_bind(host):
        from dodaios.core.control_key import get_control_key
        from dodaios.ui.web.control_auth import assert_bind_safe

        assert_bind_safe(host, get_control_key())
        if desktop:
            try:
                address = ipaddress.ip_address(host)
            except ValueError as exc:
                raise ValueError("The desktop bind host must be a local IP address.") from exc
            if not (address.is_private or address.is_link_local):
                raise ValueError("The desktop bind host must be a local IP address.")
