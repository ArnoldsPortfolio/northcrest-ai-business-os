"""Failed sign-in and password-reset requests stop with 429 and Retry-After."""

import os

import psycopg
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")
os.environ.setdefault("AUTH_RATE_STORE", "postgres")

from northcrest_api.main import app  # noqa: E402

EMAIL = "jordan.hale@summitpeak.example"
PASSWORD = "summit-peak-demo"
MIGRATE = os.environ["DATABASE_URL_MIGRATE"]


def _clear() -> None:
    with psycopg.connect(MIGRATE) as conn:
        conn.execute("DELETE FROM auth_rate_windows")
        conn.commit()


def test_normal_login_still_succeeds() -> None:
    _clear()
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text


def test_repeated_failed_logins_return_429_with_retry_after(monkeypatch) -> None:
    _clear()
    monkeypatch.setenv("AUTH_LOGIN_RATE_LIMIT", "3")
    client = TestClient(app)
    last = None
    for _ in range(3):
        last = client.post("/v1/session/login", json={"email": EMAIL, "password": "wrong-password"})
        assert last.status_code == 401
        assert last.json()["detail"] == "Unknown email or password"
    blocked = client.post("/v1/session/login", json={"email": EMAIL, "password": "wrong-password"})
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after")
    assert blocked.json() == {"detail": "Too many attempts. Try again later."}
    assert "traceback" not in blocked.text.lower()
    still_blocked = client.post("/v1/session/login", json={"email": EMAIL, "password": PASSWORD})
    assert still_blocked.status_code == 429


def test_login_limit_resets_after_the_window(monkeypatch) -> None:
    _clear()
    monkeypatch.setenv("AUTH_LOGIN_RATE_LIMIT", "2")
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": EMAIL, "password": "wrong-password"}).status_code == 401
    assert client.post("/v1/session/login", json={"email": EMAIL, "password": "wrong-password"}).status_code == 401
    assert client.post("/v1/session/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 429
    with psycopg.connect(MIGRATE) as conn:
        conn.execute("UPDATE auth_rate_windows SET expires_at = now() - interval '1 second'")
        conn.commit()
    opened = client.post("/v1/session/login", json={"email": EMAIL, "password": PASSWORD})
    assert opened.status_code == 200, opened.text


def test_failed_logins_for_one_email_are_limited_across_rotating_ips(monkeypatch) -> None:
    _clear()
    monkeypatch.setenv("AUTH_LOGIN_RATE_LIMIT", "8")
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "1")
    client = TestClient(app)
    for index in range(8):
        headers = {"X-Real-IP": f"203.0.113.{index + 1}", "X-Forwarded-For": f"198.51.100.{index + 1}"}
        failed = client.post("/v1/session/login", json={"email": EMAIL, "password": "wrong-password"}, headers=headers)
        assert failed.status_code == 401
    blocked = client.post(
        "/v1/session/login",
        json={"email": EMAIL, "password": "wrong-password"},
        headers={"X-Real-IP": "203.0.113.99", "X-Forwarded-For": "198.51.100.99"},
    )
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after")
    assert blocked.json() == {"detail": "Too many attempts. Try again later."}


def test_spoofed_forwarded_for_does_not_reset_the_login_bucket(monkeypatch) -> None:
    _clear()
    monkeypatch.setenv("AUTH_LOGIN_RATE_LIMIT", "3")
    client = TestClient(app)
    for index in range(3):
        headers = {"X-Forwarded-For": f"198.51.100.{index + 1}", "X-Real-IP": f"203.0.113.{index + 1}"}
        failed = client.post("/v1/session/login", json={"email": EMAIL, "password": "wrong-password"}, headers=headers)
        assert failed.status_code == 401
    blocked = client.post(
        "/v1/session/login",
        json={"email": EMAIL, "password": "wrong-password"},
        headers={"X-Forwarded-For": "198.51.100.50", "X-Real-IP": "203.0.113.50"},
    )
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after")


def test_trusted_proxy_ignores_spoofed_forwarded_for_when_real_ip_is_stable(monkeypatch) -> None:
    _clear()
    monkeypatch.setenv("AUTH_LOGIN_RATE_LIMIT", "3")
    monkeypatch.setenv("TRUST_PROXY_HEADERS", "1")
    client = TestClient(app)
    for index in range(3):
        headers = {"X-Real-IP": "203.0.113.10", "X-Forwarded-For": f"198.51.100.{index + 1}"}
        failed = client.post("/v1/session/login", json={"email": EMAIL, "password": "wrong-password"}, headers=headers)
        assert failed.status_code == 401
    blocked = client.post(
        "/v1/session/login",
        json={"email": EMAIL, "password": "wrong-password"},
        headers={"X-Real-IP": "203.0.113.10", "X-Forwarded-For": "198.51.100.50"},
    )
    assert blocked.status_code == 429


def test_forgot_password_is_rate_limited(monkeypatch) -> None:
    _clear()
    monkeypatch.setenv("AUTH_FORGOT_RATE_LIMIT", "2")
    client = TestClient(app)
    body = {"email": "nobody@example.test"}
    assert client.post("/v1/auth/forgot-password", json=body).status_code == 200
    assert client.post("/v1/auth/forgot-password", json=body).status_code == 200
    blocked = client.post("/v1/auth/forgot-password", json=body)
    assert blocked.status_code == 429
    assert blocked.headers.get("retry-after")
    assert blocked.json()["detail"] == "Too many attempts. Try again later."
