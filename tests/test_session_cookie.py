"""Session cookies stay HttpOnly and pick up Secure on production or HTTPS."""

import os

from fastapi.testclient import TestClient
from starlette.requests import Request

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.auth import cookie_secure  # noqa: E402
from northcrest_api.main import app  # noqa: E402

EMAIL = "jordan.hale@summitpeak.example"
PASSWORD = "summit-peak-demo"


def _cookie(response) -> str:
    return response.headers.get("set-cookie") or ""


def _request(scheme: str = "http", proto: str | None = None) -> Request:
    headers = []
    if proto is not None:
        headers.append((b"x-forwarded-proto", proto.encode()))
    return Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": scheme,
            "path": "/v1/session/login",
            "raw_path": b"/v1/session/login",
            "query_string": b"",
            "headers": headers,
            "client": ("127.0.0.1", 123),
            "server": ("testserver", 80),
        }
    )


def test_cookie_secure_is_off_for_local_plain_http(monkeypatch) -> None:
    monkeypatch.setenv("NORTHCREST_ENV", "local")
    assert cookie_secure(_request("http")) is False


def test_cookie_secure_is_on_in_production(monkeypatch) -> None:
    monkeypatch.setenv("NORTHCREST_ENV", "production")
    assert cookie_secure(_request("http")) is True


def test_cookie_secure_respects_https_and_forwarded_https(monkeypatch) -> None:
    monkeypatch.setenv("NORTHCREST_ENV", "local")
    assert cookie_secure(_request("https")) is True
    assert cookie_secure(_request("http", "https")) is True
    assert cookie_secure(_request("http", "https,http")) is True
    assert cookie_secure(_request("http", "http")) is False


def test_login_cookie_omits_secure_on_local_http() -> None:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    cookie = _cookie(response)
    assert "nc_session=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie or "samesite=lax" in cookie.lower()
    assert "Secure" not in cookie


def test_login_cookie_sets_secure_in_production(monkeypatch) -> None:
    monkeypatch.setenv("NORTHCREST_ENV", "production")
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    cookie = _cookie(response)
    assert "Secure" in cookie
    assert "HttpOnly" in cookie


def test_login_cookie_sets_secure_for_forwarded_https() -> None:
    client = TestClient(app)
    response = client.post(
        "/v1/session/login",
        json={"email": EMAIL, "password": PASSWORD},
        headers={"X-Forwarded-Proto": "https"},
    )
    assert response.status_code == 200, response.text
    assert "Secure" in _cookie(response)


def test_logout_clears_cookie_with_matching_flags() -> None:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 200
    gone = client.post("/v1/session/logout", headers={"X-Forwarded-Proto": "https"})
    cookie = _cookie(gone)
    assert "nc_session=" in cookie
    assert "HttpOnly" in cookie
    assert "Secure" in cookie
