"""Login, password-reset, and signup rate limits. Postgres is the shared store; memory is the test fallback."""

from __future__ import annotations

import ipaddress
import os
import time

import psycopg
from fastapi import HTTPException, Request
from psycopg.rows import dict_row

_MEMORY: dict[str, tuple[float, int]] = {}
TOO_MANY = "Too many attempts. Try again later."


def client_ip(request: Request) -> str:
    """Client IP for rate limits. Trust Railway's X-Real-IP only when proxy trust is on."""
    if _trust_proxy():
        real_ip = _parse_ip((request.headers.get("x-real-ip") or "").strip())
        if real_ip:
            return real_ip
    host = request.client.host if request.client else ""
    return _parse_ip(host) or "unknown"


def normalize_email(email: str) -> str:
    return email.strip().lower()


def reject_if_blocked(request: Request, bucket: str, identifier: str) -> None:
    retry_after = _first_block(_limit_keys(request, bucket, identifier), _limits(bucket)[0])
    if retry_after:
        raise HTTPException(status_code=429, detail=TOO_MANY, headers={"Retry-After": str(retry_after)})


def record_failure(request: Request, bucket: str, identifier: str) -> None:
    limit, window = _limits(bucket)
    retry_after = 0
    for key in _limit_keys(request, bucket, identifier):
        retry_after = max(retry_after, _hit(key, limit, window))
    if retry_after:
        raise HTTPException(status_code=429, detail=TOO_MANY, headers={"Retry-After": str(retry_after)})


def enforce(request: Request, bucket: str, identifier: str) -> None:
    reject_if_blocked(request, bucket, identifier)
    record_failure(request, bucket, identifier)


def clear(request: Request, bucket: str, identifier: str) -> None:
    for key in _limit_keys(request, bucket, identifier):
        _clear_key(key)


def reset_memory() -> None:
    _MEMORY.clear()


def _limit_keys(request: Request, bucket: str, identifier: str) -> list[str]:
    keys = [f"{bucket}:{client_ip(request)}:{identifier}"]
    if bucket == "login":
        keys.append(f"{bucket}:email:{identifier}")
    if bucket == "signup":
        keys.append(f"{bucket}:ip:{client_ip(request)}")
    return keys


def _first_block(keys: list[str], limit: int) -> int:
    waits = [_blocked(key, limit) for key in keys]
    blocked = [wait for wait in waits if wait]
    return max(blocked) if blocked else 0


def _limits(bucket: str) -> tuple[int, int]:
    window = int(os.environ.get("AUTH_RATE_WINDOW_SECONDS", "900") or "900")
    if bucket == "login":
        return int(os.environ.get("AUTH_LOGIN_RATE_LIMIT", "8") or "8"), window
    if bucket == "forgot":
        return int(os.environ.get("AUTH_FORGOT_RATE_LIMIT", "5") or "5"), window
    if bucket == "signup":
        return int(os.environ.get("AUTH_SIGNUP_RATE_LIMIT", "5") or "5"), window
    if bucket == "feedback":
        return int(os.environ.get("FEEDBACK_RATE_LIMIT", "8") or "8"), window
    return int(os.environ.get("AUTH_RESET_RATE_LIMIT", "10") or "10"), window


def _store() -> str:
    chosen = os.environ.get("AUTH_RATE_STORE", "").strip().lower()
    if chosen in {"memory", "postgres"}:
        return chosen
    return "postgres"


def _blocked(key: str, limit: int) -> int:
    if _store() == "memory":
        return _blocked_memory(key, limit)
    return _blocked_postgres(key, limit)


def _hit(key: str, limit: int, window: int) -> int:
    if _store() == "memory":
        return _hit_memory(key, limit, window)
    return _hit_postgres(key, limit, window)


def _blocked_memory(key: str, limit: int) -> int:
    started, count = _MEMORY.get(key, (0.0, 0))
    window = int(os.environ.get("AUTH_RATE_WINDOW_SECONDS", "900") or "900")
    if not started or time.time() - started >= window or count < limit:
        return 0
    return max(1, int(window - (time.time() - started)))


def _hit_memory(key: str, limit: int, window: int) -> int:
    now = time.time()
    started, count = _MEMORY.get(key, (now, 0))
    if now - started >= window:
        started, count = now, 0
    count += 1
    _MEMORY[key] = (started, count)
    if count > limit:
        return max(1, int(window - (now - started)))
    return 0


def _blocked_postgres(key: str, limit: int) -> int:
    row = _call("SELECT * FROM app_auth_rate_blocked(%s, %s)", (key, limit))
    if row and row["blocked"]:
        return int(row["retry_after"] or 1)
    return 0


def _hit_postgres(key: str, limit: int, window: int) -> int:
    row = _call("SELECT * FROM app_auth_rate_hit(%s, %s, %s)", (key, limit, window))
    if row and not row["allowed"]:
        return int(row["retry_after"] or 1)
    return 0


def _clear_key(key: str) -> None:
    if _store() == "memory":
        _MEMORY.pop(key, None)
        return
    _clear_postgres(key)


def _clear_postgres(key: str) -> None:
    dsn = os.environ.get("DATABASE_URL", "")
    if not dsn:
        return
    with psycopg.connect(dsn) as conn:
        conn.execute("SELECT app_auth_rate_clear(%s)", (key,))
        conn.commit()


def _call(sql: str, params: tuple) -> dict | None:
    dsn = os.environ["DATABASE_URL"]
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        row = conn.execute(sql, params).fetchone()
        conn.commit()
    return row


def _trust_proxy() -> bool:
    flag = os.environ.get("TRUST_PROXY_HEADERS", "").strip().lower()
    if flag in {"1", "true", "yes"}:
        return True
    return os.environ.get("NORTHCREST_ENV", "local") in {"production", "staging"}


def _parse_ip(value: str) -> str:
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return ""
