"""Pro hard caps block one company. Voice minutes come from the call duration and stay inside that company."""

import base64
import hashlib
import hmac
import os
from urllib.parse import urlencode

import psycopg
import pytest
from fastapi.testclient import TestClient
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
BASE = "https://desk.example.test"
TOKEN = "test-signalwire-key"
SUMMIT_NUMBER = "3035550177"
RED_NUMBER = "3035550178"
ROOT = "/v1/webhooks/signalwire/voice"


class FakeMailer:
    def send(self, to: str, subject: str, body: str) -> None:
        return


def _login(email: str) -> TestClient:
    client = TestClient(app)
    password = StaffLogin().password_for(email)
    assert client.post("/v1/session/login", json={"email": email, "password": password}).status_code == 200
    return client


def _tenant(email: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        return str(conn.execute("SELECT tenant_id FROM users WHERE email = %s", (email,)).fetchone()["tenant_id"])


def _ids() -> tuple[str, str]:
    return _tenant(SUMMIT), _tenant(RED)


def _set_tier(tier: str) -> None:
    summit, red = _ids()
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            """
            UPDATE tenant_entitlements
            SET plan_tier = %s, feature_overrides = '{}'::jsonb
            WHERE tenant_id IN (%s, %s)
            """,
            (tier, summit, red),
        )
        conn.execute("DELETE FROM tenant_quotas WHERE tenant_id IN (%s, %s)", (summit, red))


def _clear_usage() -> None:
    summit, red = _ids()
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM model_usage WHERE tenant_id IN (%s, %s)", (summit, red))
        conn.execute("DELETE FROM pilot_outbound_usage WHERE tenant_id IN (%s, %s)", (summit, red))
        conn.execute("DELETE FROM call_logs WHERE call_sid LIKE 'CAminutes%'")
        conn.execute("DELETE FROM campaign_sends WHERE tenant_id IN (%s, %s)", (summit, red))
        conn.execute("DELETE FROM email_campaigns WHERE tenant_id IN (%s, %s)", (summit, red))
        conn.execute("DELETE FROM sms_messages WHERE tenant_id IN (%s, %s) AND body IN ('Hello', 'Again')", (summit, red))
        conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name LIKE 'Pro cap %')")
        conn.execute("DELETE FROM consent_records WHERE phone IN ('+13035550191', '+13035550192')")
        conn.execute("DELETE FROM contacts WHERE full_name LIKE 'Pro cap %'")
        conn.execute(
            "UPDATE texting_settings SET from_number = '', quiet_start = '20:00', quiet_end = '08:00' WHERE tenant_id IN (%s, %s)",
            (summit, red),
        )
        conn.execute("UPDATE voice_settings SET enabled = false, transfer_number = '' WHERE tenant_id IN (%s, %s)", (summit, red))


def _seed_tokens(email: str, prompt: int) -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            """
            INSERT INTO model_usage (tenant_id, turn_id, kind, model, prompt_tokens, completion_tokens, created_at)
            VALUES (%s, gen_random_uuid(), 'reply', 'cap-check', %s, 0, now())
            """,
            (_tenant(email), prompt),
        )


def _seed_outbound(email: str, channel: str, count: int) -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            """
            INSERT INTO pilot_outbound_usage (tenant_id, channel, period_start, sent_count)
            VALUES (%s, %s, date_trunc('month', now())::date, %s)
            ON CONFLICT (tenant_id, channel, period_start)
            DO UPDATE SET sent_count = EXCLUDED.sent_count
            """,
            (_tenant(email), channel, count),
        )


def _voice_used(email: str) -> int:
    with psycopg.connect(MIGRATE) as conn:
        row = conn.execute(
            """
            SELECT sent_count FROM pilot_outbound_usage
            WHERE tenant_id = %s AND channel = 'voice' AND period_start = date_trunc('month', now())::date
            """,
            (_tenant(email),),
        ).fetchone()
    return 0 if row is None else int(row[0])


def _chat(client: TestClient):
    thread = client.post("/v1/assistant/threads", json={"channel": "text"})
    assert thread.status_code == 200, thread.text
    return client.post(f"/v1/assistant/threads/{thread.json()['id']}/messages", json={"text": "What is waiting?", "modality": "text"})


def _consented(client: TestClient, name: str, phone: str) -> str:
    tenant = client.get("/v1/me").json()["tenant_id"]
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        contact = conn.execute(
            "INSERT INTO contacts (tenant_id, full_name, phone, email) VALUES (%s, %s, %s, %s) RETURNING id",
            (tenant, name, phone, f"{phone}@example.test"),
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO consent_records (tenant_id, phone, channel, granted, source, evidence) VALUES (%s, %s, 'sms', true, 'test', 'pro cap')",
            (tenant, f"+1{phone}"),
        )
    return str(contact)


def _arm_phone(client: TestClient, number: str) -> None:
    client.put("/v1/texting/settings", json={"from_number": number, "quiet_start": "00:00", "quiet_end": "00:00"})
    saved = client.put(
        "/v1/voice/settings",
        json={"enabled": True, "transfer_number": "", "open_start": "00:00", "open_end": "23:59", "open_days": "1,2,3,4,5,6,7"},
    )
    assert saved.status_code == 200, saved.text


def _post(path: str, number: str, params: dict):
    full = {"To": f"+1{number}", "From": "+13035550123", **params}
    data = BASE + path + "".join(f"{key}{full[key]}" for key in sorted(full))
    signature = base64.b64encode(hmac.new(TOKEN.encode(), data.encode(), hashlib.sha1).digest()).decode()
    headers = {"X-SignalWire-Signature": signature, "Content-Type": "application/x-www-form-urlencoded"}
    return TestClient(app).post(path, content=urlencode(full), headers=headers)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", TOKEN)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setattr(marketing_routes.SmtpMailer, "from_env", classmethod(lambda cls: FakeMailer()))
    _set_tier("tier_3")
    _clear_usage()
    yield
    _clear_usage()
    _set_tier("tier_3")


def test_pro_token_email_and_sms_caps_block_only_that_company() -> None:
    _seed_tokens(SUMMIT, 1_000_000)
    blocked = _chat(_login(SUMMIT))
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "This company's pilot daily AI usage limit was reached. Try again tomorrow."
    assert _chat(_login(RED)).status_code == 200

    _seed_outbound(SUMMIT, "email", 5_000)
    owner = _login(SUMMIT)
    campaign = owner.post("/v1/marketing/campaigns", json={"name": "Pro", "subject": "Hi", "body": "Hello"}).json()
    refused = owner.post(f"/v1/marketing/campaigns/{campaign['id']}/test")
    assert refused.status_code == 429
    assert refused.json()["detail"] == "This company's pilot monthly email limit was reached."
    other = _login(RED)
    other_campaign = other.post("/v1/marketing/campaigns", json={"name": "Other", "subject": "Hi", "body": "Hello"}).json()
    assert other.post(f"/v1/marketing/campaigns/{other_campaign['id']}/test").status_code == 200

    _seed_outbound(SUMMIT, "sms", 1_500)
    owner.put("/v1/texting/settings", json={"from_number": SUMMIT_NUMBER, "quiet_start": "00:00", "quiet_end": "00:00"})
    contact = _consented(owner, "Pro cap Cy", "3035550191")
    text = owner.post(f"/v1/texting/threads/{contact}/send", json={"body": "Hello"})
    assert text.status_code == 429
    assert text.json()["detail"] == "This company's pilot monthly SMS limit was reached."
    other.put("/v1/texting/settings", json={"from_number": RED_NUMBER, "quiet_start": "00:00", "quiet_end": "00:00"})
    red_contact = _consented(other, "Pro cap Red", "3035550192")
    assert other.post(f"/v1/texting/threads/{red_contact}/send", json={"body": "Hello"}).status_code == 200


def test_pro_voice_minutes_bill_the_call_and_stop_the_next_one() -> None:
    summit, red = _login(SUMMIT), _login(RED)
    _arm_phone(summit, SUMMIT_NUMBER)
    _arm_phone(red, RED_NUMBER)
    _seed_outbound(SUMMIT, "voice", 1_000)
    capped = _post(ROOT, SUMMIT_NUMBER, {"CallSid": "CAminutes-cap"})
    assert capped.status_code == 200
    assert "voice minutes for the month" in capped.text
    assert "<Hangup/>" in capped.text and "<Gather" not in capped.text
    assert _voice_used(SUMMIT) == 1_000

    opened = _post(ROOT, RED_NUMBER, {"CallSid": "CAminutes-open"})
    assert "automated receptionist" in opened.text and "<Gather" in opened.text
    _post(ROOT + "/status", RED_NUMBER, {"CallSid": "CAminutes-open", "CallDuration": "61"})
    assert _voice_used(RED) == 2
    _post(ROOT + "/status", RED_NUMBER, {"CallSid": "CAminutes-open", "CallDuration": "61"})
    assert _voice_used(RED) == 2
    _post(ROOT + "/status", RED_NUMBER, {"CallSid": "CAminutes-open", "CallDuration": "121"})
    assert _voice_used(RED) == 3
    assert _voice_used(SUMMIT) == 1_000

    thread = summit.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    desk = summit.post(f"/v1/assistant/threads/{thread}/voice", json={"audio_base64": "Y2xpcA=="})
    assert desk.status_code == 429
    assert "voice minute" in desk.json()["detail"].lower()
    other_thread = red.post("/v1/assistant/threads", json={"channel": "text"}).json()["id"]
    other_desk = red.post(f"/v1/assistant/threads/{other_thread}/voice", json={"audio_base64": "Y2xpcA=="})
    assert other_desk.status_code == 200
    assert other_desk.json()["available"] is False


def test_tier_voice_caps_follow_the_plan_and_a_zero_override_lifts_pro() -> None:
    owner = _login(SUMMIT)
    _arm_phone(owner, SUMMIT_NUMBER)
    _set_tier("tier_1")
    _seed_outbound(SUMMIT, "voice", 100)
    starter = _post(ROOT, SUMMIT_NUMBER, {"CallSid": "CAminutes-starter"})
    assert "voice minutes for the month" in starter.text
    _set_tier("tier_2")
    growth = _post(ROOT, SUMMIT_NUMBER, {"CallSid": "CAminutes-growth"})
    assert "<Gather" in growth.text
    _seed_outbound(SUMMIT, "voice", 400)
    blocked = _post(ROOT, SUMMIT_NUMBER, {"CallSid": "CAminutes-growth-cap"})
    assert "voice minutes for the month" in blocked.text

    _set_tier("tier_3")
    _seed_outbound(SUMMIT, "voice", 1_000)
    admin = _login(PlatformAdminAccount.EMAIL)
    saved = admin.put(
        f"/v1/platform/quotas/{_tenant(SUMMIT)}",
        json={
            "plan_tier": "tier_3",
            "daily_token_limit": None,
            "monthly_token_limit": None,
            "monthly_email_limit": None,
            "monthly_sms_limit": None,
            "monthly_voice_minute_limit": 0,
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["effective"]["monthly_voice_minute_limit"] == 0
    assert saved.json()["effective"]["monthly_sms_limit"] == 1_500
    reopened = _post(ROOT, SUMMIT_NUMBER, {"CallSid": "CAminutes-override"})
    assert "<Gather" in reopened.text
