"""API listen address. Railway injects PORT. Local default is 8000."""

import os
from collections.abc import Mapping

BIND_HOST = "0.0.0.0"
DEFAULT_PORT = 8000


def bind_host() -> str:
    return BIND_HOST


def bind_port(environ: Mapping[str, str] | None = None) -> int:
    env = os.environ if environ is None else environ
    raw = env.get("PORT", "").strip()
    if not raw:
        return DEFAULT_PORT
    return _tcp_port(raw)


def _tcp_port(raw: str) -> int:
    if not raw.isdigit():
        raise RuntimeError("PORT must be an integer")
    port = int(raw)
    if port < 1 or port > 65535:
        raise RuntimeError("PORT must be a TCP port")
    return port
