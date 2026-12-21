"""Platform admin observability: 403 for a company owner, redacted logs, retention, and a unified payload."""

import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_observability.railway import RailwayDeploy
from northcrest_observability.recorder import ObservabilityRecorder
from northcrest_observability.redact import LogRedactor
from northcrest_observability.retention import RetentionWindow
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_PLATFORM", "postgresql://northcrest_platform:northcrest_platform@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_WORKER", "postgresql://northcrest_worker:northcrest_worker@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")
os.environ.setdefault("PLATFORM_ADMIN_PASSWORD", "ci-platform-admin")

from northcrest_api.main import app  # noqa: E402
from northcrest_db.platform_admin import PlatformAdminAccount  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP = os.environ["DATABASE_URL"]
WORKER = os.environ["DATABASE_URL_WORKER"]
SUMMIT = "jordan.hale@summitpeak.example"


def _login(email: str) -> TestClient:
    client = TestClient(app)
    password = StaffLogin().password_for(email)
    assert client.post("/v1/session/login", json={"email": email, "password": password}).status_code == 200
    return client


def test_retention_window_defaults_and_clamps() -> None:
    window = RetentionWindow()
    assert window.days("") == 21
    assert window.days("7") == 14
    assert window.days("90") == 30
    assert window.days("21") == 21
    assert window.days("nope") == 21


def test_redactor_strips_secrets_and_personal_data() -> None:
    cleaned = LogRedactor().clean("password=hunter2 Bearer abc.def user@example.test 702-555-0100")
    assert "hunter2" not in cleaned
    assert "abc.def" not in cleaned
    assert "user@example.test" not in cleaned
    assert "702-555-0100" not in cleaned
    assert "[redacted-secret]" in cleaned
    assert "[redacted-email]" in cleaned
    assert "[redacted-phone]" in cleaned


def test_railway_is_not_configured_without_a_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RAILWAY_API_TOKEN", raising=False)
    assert RailwayDeploy().snapshot() == {"status": "not_configured"}


def test_only_the_platform_admin_can_read_observability() -> None:
    owner = _login(SUMMIT)
    assert owner.get("/v1/admin/observability").status_code == 403
    admin = _login(PlatformAdminAccount.EMAIL)
    response = admin.get("/v1/admin/observability")
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) >= {"health", "funnel", "sms", "errors", "retention_days"}
    assert body["health"]["railway"]["status"] in {"not_configured", "unavailable", "SUCCESS", "BUILDING", "DEPLOYING", "FAILED"}
    assert set(body["funnel"]["tenants_by_tier"]) == {"pilot", "tier_1", "tier_2", "tier_3"}
    dumped = str(body).lower()
    assert "password" not in dumped
    assert "api_key" not in dumped
    assert "@summitpeak.example" not in dumped
    assert "jordan hale" not in dumped


def test_observability_filters_and_hides_tenant_reads() -> None:
    recorder = ObservabilityRecorder(APP)
    recorder.api_error("/v1/demo", "token=super-secret boom", 500, 12)
    recorder.run("scheduler", "briefings", "ok", 8, {"made": 1, "failed": 0, "tenants": 2}, "Briefing run")
    admin = _login(PlatformAdminAccount.EMAIL)
    errors = admin.get("/v1/admin/observability?level=error&category=api").json()
    assert errors["errors"]["recent"]
    assert all(row["level"] == "error" and row["category"] == "api" for row in errors["errors"]["recent"])
    assert all("super-secret" not in row["message"] for row in errors["errors"]["recent"])
    runs = admin.get("/v1/admin/observability?category=scheduler").json()
    assert any(row["source"] == "briefings" for row in runs["errors"]["runs"])
    with psycopg.connect(APP) as conn:
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("SELECT count(*) FROM observability_events")


def test_prune_drops_rows_outside_the_retention_window() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            """
            INSERT INTO observability_events (category, level, service, source, message, created_at)
            VALUES ('api', 'error', 'api', '/v1/old', 'stale', now() - interval '40 days')
            """
        )
    removed = ObservabilityRecorder(WORKER).prune()
    assert removed >= 1
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        left = conn.execute("SELECT count(*) AS n FROM observability_events WHERE source = '/v1/old'").fetchone()
    assert int(left["n"]) == 0


def test_unhandled_error_is_recorded_without_the_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    from northcrest_api import observability_routes

    def boom(*_args, **_kwargs):
        raise RuntimeError("password=leak-me")

    monkeypatch.setattr(observability_routes.ObservabilitySnapshot, "build", boom)
    admin = _login(PlatformAdminAccount.EMAIL)
    with pytest.raises(RuntimeError):
        admin.get("/v1/admin/observability")
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT message FROM observability_events WHERE source = '/v1/admin/observability' ORDER BY created_at DESC LIMIT 1").fetchone()
    assert row is not None
    assert "leak-me" not in row["message"]
    assert "RuntimeError" in row["message"]
