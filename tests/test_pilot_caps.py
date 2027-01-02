"""Pilot caps stop one company without blocking another, and a tenant override wins over the env default."""

import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_core.pilot import PilotLimits
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_PLATFORM", "postgresql://northcrest_platform:northcrest_platform@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")
os.environ.setdefault("PLATFORM_ADMIN_PASSWORD", "ci-platform-admin")

from northcrest_api import marketing_routes  # noqa: E402
from northcrest_api.main import app  # noqa: E402
from northcrest_db.platform_admin import PlatformAdminAccount  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
SUMMIT = "jordan.hale@summitpeak.example"
RED = "taylor.ortiz@redmesa.example"


class FakeMailer:
    sent: list = []

    def send(self, to: str, subject: str, body: str) -> None:
        FakeMailer.sent.append((to, subject, body))


def _login(email: str) -> TestClient:
    client = TestClient(app)
    password = StaffLogin().password_for(email)
    assert client.post("/v1/session/login", json={"email": email, "password": password}).status_code == 200
    return client


def _tenant(email: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        return str(conn.execute("SELECT tenant_id FROM users WHERE email = %s", (email,)).fetchone()["tenant_id"])


def _tokens(email: str, prompt: int, completion: int, age: str = "0 hours") -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            """
            INSERT INTO model_usage (tenant_id, turn_id, kind, model, prompt_tokens, completion_tokens, created_at)
            VALUES (%s, gen_random_uuid(), 'reply', 'm', %s, %s, now() - %s::interval)
            """,
            (_tenant(email), prompt, completion, age),
        )


def _chat(client: TestClient):
    thread = client.post("/v1/assistant/threads", json={"channel": "text"})
    assert thread.status_code == 200, thread.text
    return client.post(f"/v1/assistant/threads/{thread.json()['id']}/messages", json={"text": "What is waiting?", "modality": "text"})


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    FakeMailer.sent = []
    monkeypatch.setattr(marketing_routes.SmtpMailer, "from_env", classmethod(lambda cls: FakeMailer()))
    monkeypatch.setenv("OPENAI_API_KEY", "")
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            """
            UPDATE tenant_entitlements
            SET plan_tier = 'pilot', feature_overrides = '{"marketing": true}'::jsonb
            WHERE tenant_id IN (SELECT tenant_id FROM users WHERE email IN (%s, %s))
            """,
            (SUMMIT, RED),
        )
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM model_usage")
        conn.execute("DELETE FROM pilot_outbound_usage")
        conn.execute("DELETE FROM tenant_quotas")
        conn.execute("DELETE FROM assistant_messages")
        conn.execute("DELETE FROM assistant_threads")
        conn.execute("DELETE FROM campaign_sends")
        conn.execute("DELETE FROM email_campaigns")
        conn.execute("DELETE FROM sms_messages")
        conn.execute("DELETE FROM consent_records WHERE phone LIKE '+1303555018%'")
        conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name LIKE 'Pilot cap%')")
        conn.execute("DELETE FROM contacts WHERE full_name LIKE 'Pilot cap%'")
        conn.execute(
            """
            UPDATE tenant_entitlements
            SET plan_tier = 'tier_3', feature_overrides = '{}'::jsonb
            WHERE tenant_id IN (SELECT tenant_id FROM users WHERE email IN (%s, %s))
            """,
            (SUMMIT, RED),
        )
        conn.execute("UPDATE texting_settings SET from_number = '', quiet_start = '20:00', quiet_end = '08:00'")


def test_daily_token_cap_returns_429_and_leaves_the_other_company_open(monkeypatch) -> None:
    monkeypatch.setenv("PILOT_DAILY_TOKEN_LIMIT", "100")
    monkeypatch.setenv("PILOT_MONTHLY_TOKEN_LIMIT", "0")
    _tokens(SUMMIT, 80, 30)
    blocked = _chat(_login(SUMMIT))
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "This company's pilot daily AI usage limit was reached. Try again tomorrow."
    opened = _chat(_login(RED))
    assert opened.status_code == 200, opened.text


def test_monthly_token_cap_returns_429(monkeypatch) -> None:
    monkeypatch.setenv("PILOT_DAILY_TOKEN_LIMIT", "0")
    monkeypatch.setenv("PILOT_MONTHLY_TOKEN_LIMIT", "50")
    _tokens(SUMMIT, 40, 20, "1 minute")  # not "days": two days ago is last month on the 1st and 2nd
    blocked = _chat(_login(SUMMIT))
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "This company's pilot monthly AI usage limit was reached. Try again next month."
    stream = _login(SUMMIT)
    thread = stream.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    refused = stream.post(f"/v1/assistant/threads/{thread}/stream", json={"text": "Hello", "modality": "text"})
    assert refused.status_code == 429


def test_monthly_email_cap_returns_429_and_does_not_block_password_reset(monkeypatch) -> None:
    monkeypatch.setenv("PILOT_MONTHLY_EMAIL_LIMIT", "1")
    owner = _login(SUMMIT)
    campaign = owner.post("/v1/marketing/campaigns", json={"name": "Pilot", "subject": "Hi", "body": "Hello"}).json()
    first = owner.post(f"/v1/marketing/campaigns/{campaign['id']}/test")
    assert first.status_code == 200, first.text
    second = owner.post(f"/v1/marketing/campaigns/{campaign['id']}/test")
    assert second.status_code == 429
    assert second.json()["detail"] == "This company's pilot monthly email limit was reached."
    other = _login(RED)
    other_campaign = other.post("/v1/marketing/campaigns", json={"name": "Other", "subject": "Hi", "body": "Hello"}).json()
    assert other.post(f"/v1/marketing/campaigns/{other_campaign['id']}/test").status_code == 200
    reset = TestClient(app).post("/v1/auth/forgot-password", json={"email": SUMMIT})
    assert reset.status_code == 200


def test_monthly_sms_cap_returns_429(monkeypatch) -> None:
    monkeypatch.setenv("PILOT_MONTHLY_SMS_LIMIT", "1")
    owner = _login(SUMMIT)
    owner.put("/v1/texting/settings", json={"from_number": "3035550100", "quiet_start": "00:00", "quiet_end": "00:00"})
    contact = _consented(owner, "Pilot cap Cy", "3035550181")
    first = owner.post(f"/v1/texting/threads/{contact}/send", json={"body": "Hello"})
    assert first.status_code == 200, first.text
    second = owner.post(f"/v1/texting/threads/{contact}/send", json={"body": "Again"})
    assert second.status_code == 429
    assert second.json()["detail"] == "This company's pilot monthly SMS limit was reached."
    other = _login(RED)
    other.put("/v1/texting/settings", json={"from_number": "3035550100", "quiet_start": "00:00", "quiet_end": "00:00"})
    red_contact = _consented(other, "Pilot cap Red", "3035550182")
    assert other.post(f"/v1/texting/threads/{red_contact}/send", json={"body": "Hello"}).status_code == 200


def test_a_tenant_override_beats_the_env_default(monkeypatch) -> None:
    monkeypatch.setenv("PILOT_DAILY_TOKEN_LIMIT", "100000")
    monkeypatch.setenv("PILOT_MONTHLY_TOKEN_LIMIT", "0")
    admin = _login(PlatformAdminAccount.EMAIL)
    summit = _tenant(SUMMIT)
    saved = admin.put(
        f"/v1/platform/quotas/{summit}", json={"daily_token_limit": 10, "monthly_token_limit": None, "monthly_email_limit": None, "monthly_sms_limit": None}
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["effective"]["daily_token_limit"] == 10
    _tokens(SUMMIT, 8, 4)
    blocked = _chat(_login(SUMMIT))
    assert blocked.status_code == 429
    assert _chat(_login(RED)).status_code == 200
    cleared = admin.put(
        f"/v1/platform/quotas/{summit}",
        json={"daily_token_limit": 0, "monthly_token_limit": None, "monthly_email_limit": None, "monthly_sms_limit": None},
    )
    assert cleared.status_code == 200
    assert cleared.json()["effective"]["daily_token_limit"] == 0
    assert _chat(_login(SUMMIT)).status_code == 200


def test_only_the_platform_admin_can_read_or_change_quotas() -> None:
    owner = _login(SUMMIT)
    assert owner.get("/v1/platform/quotas").status_code == 403
    admin = _login(PlatformAdminAccount.EMAIL)
    listed = admin.get("/v1/platform/quotas")
    assert listed.status_code == 200
    names = {row["name"] for row in listed.json()["companies"]}
    assert "Summit Peak Home Services" in names
    assert PilotLimits().daily_tokens() == 100_000


def _consented(client: TestClient, name: str, phone: str) -> str:
    email = client.get("/v1/me").json()
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT tenant_id FROM users WHERE tenant_id = %s", (email["tenant_id"],)).fetchone()[0]
        contact = conn.execute(
            "INSERT INTO contacts (tenant_id, full_name, phone, email) VALUES (%s, %s, %s, %s) RETURNING id",
            (tenant, name, phone, f"{phone}@example.test"),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO consent_records (tenant_id, phone, channel, granted, source, evidence) VALUES (%s, %s, 'sms', true, 'test', 'pilot cap')",
            (tenant, f"+1{phone}"),
        )
    return str(contact)
