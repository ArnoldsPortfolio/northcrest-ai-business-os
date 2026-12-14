"""DATABASE_URL_PLATFORM is required. Missing values do not fall back to localhost."""

import pytest
from fastapi.testclient import TestClient
from northcrest_api import main
from northcrest_api.auth import load_settings


def test_configured_platform_url_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    _local_database(monkeypatch)
    monkeypatch.setenv("DATABASE_URL_PLATFORM", "postgresql://northcrest_platform:from-the-env@db.internal:5432/northcrest")
    settings = load_settings()
    assert settings.platform_url == "postgresql://northcrest_platform:from-the-env@db.internal:5432/northcrest"


def test_blank_platform_url_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    _local_database(monkeypatch)
    monkeypatch.setenv("DATABASE_URL_PLATFORM", "   ")
    with pytest.raises(RuntimeError, match="no localhost fallback"):
        load_settings()


def test_missing_platform_url_fails_outside_local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NORTHCREST_ENV", "staging")
    monkeypatch.setenv("SESSION_SECRET", "staging-test-secret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@db.internal:5432/northcrest")
    monkeypatch.delenv("DATABASE_URL_PLATFORM", raising=False)
    with pytest.raises(RuntimeError, match="Railway variables"):
        load_settings()


def test_startup_fails_when_platform_url_is_missing_outside_local(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NORTHCREST_ENV", "staging")
    monkeypatch.setenv("SESSION_SECRET", "staging-test-secret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@db.internal:5432/northcrest")
    monkeypatch.delenv("DATABASE_URL_PLATFORM", raising=False)
    main.SETTINGS = None
    try:
        with pytest.raises(RuntimeError, match="DATABASE_URL_PLATFORM"):
            with TestClient(main.app):
                pass
    finally:
        main.SETTINGS = None


def _local_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NORTHCREST_ENV", "local")
    monkeypatch.setenv("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
