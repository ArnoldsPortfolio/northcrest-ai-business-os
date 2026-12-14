"""Public surface: docs stay off, and health names no host."""

import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ["ENABLE_API_DOCS"] = "false"

from northcrest_api.docs_policy import ApiDocsPolicy  # noqa: E402
from northcrest_api.health import HealthStatusFactory  # noqa: E402
from northcrest_api.main import app  # noqa: E402

_HIDDEN = ("/docs", "/redoc", "/openapi.json")
_LEAKS = ("budget_vm", "neon", "hosting", "hetzner", "digitalocean", "aurora", "monthly_budget")


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def test_docs_return_404_when_disabled(client: TestClient) -> None:
    assert app.docs_url is None
    assert app.redoc_url is None
    assert app.openapi_url is None
    for path in _HIDDEN:
        response = client.get(path)
        assert response.status_code == 404, path


def test_flag_cannot_open_docs_outside_local() -> None:
    urls = ApiDocsPolicy(env="staging", enabled=True).urls()
    assert urls.docs_url is None
    assert urls.redoc_url is None
    assert urls.openapi_url is None
    probe = TestClient(FastAPI(docs_url=urls.docs_url, redoc_url=urls.redoc_url, openapi_url=urls.openapi_url))
    for path in _HIDDEN:
        assert probe.get(path).status_code == 404


@pytest.mark.parametrize("env", ["local", "dev", "development"])
def test_local_flag_exposes_docs(env: str) -> None:
    urls = ApiDocsPolicy(env=env, enabled=True).urls()
    assert urls.docs_url == "/docs"
    assert urls.redoc_url == "/redoc"
    assert urls.openapi_url == "/openapi.json"


def test_docs_default_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENABLE_API_DOCS", raising=False)
    monkeypatch.setenv("NORTHCREST_ENV", "local")
    urls = ApiDocsPolicy.from_environ().urls()
    assert urls.docs_url is None
    assert urls.redoc_url is None
    assert urls.openapi_url is None


def test_health_returns_200_without_infra_details(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NORTHCREST_VERSION", "9.9.9")
    monkeypatch.delenv("NORTHCREST_COMMIT", raising=False)
    monkeypatch.delenv("RAILWAY_GIT_COMMIT_SHA", raising=False)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True, "version": "9.9.9"}
    text = response.text.lower()
    for leak in _LEAKS:
        assert leak not in text


def test_health_uses_commit_when_version_is_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NORTHCREST_VERSION", "  ")
    monkeypatch.setenv("NORTHCREST_COMMIT", "abc123")
    monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA", "ignored")
    assert HealthStatusFactory().from_environ().payload() == {"ok": True, "version": "abc123"}


def test_health_needs_no_session(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert set(body) == {"ok", "version"}
