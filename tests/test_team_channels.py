"""Department channels, job threads, @mentions, and teammate SMS fallback."""

import base64
import hashlib
import hmac
import os
from datetime import datetime, timezone
from urllib.parse import urlencode
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_db.session import tenant_connection
from northcrest_team.mentions import MentionParser, TeammateRef, department_for
from psycopg.errors import InsufficientPrivilege
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP = os.environ["DATABASE_URL"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
TECH = "riley.brooks@summitpeak.example"
OTHER = "taylor.ortiz@redmesa.example"
BASE = "https://desk.example.test"
TOKEN = "test-signalwire-key"
FROM_NUMBER = "3035550199"
TECH_PHONE = "7025550188"
OPEN = datetime(2026, 6, 15, 18, 0, tzinfo=timezone.utc)
QUIET = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)


class RecordingSms:
    name = "signalwire"

    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send(self, to: str, body: str, from_number: str) -> dict:
        self.sent.append({"to": to, "body": body, "from": from_number})
        return {"provider_id": "SM-team", "status": "sent"}


def _client(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


def _person(people: list[dict], email: str) -> dict:
    return next(row for row in people if row["handle"] == email.split("@", 1)[0])


def _channel(channels: list[dict], slug: str) -> dict:
    return next(row for row in channels if row["slug"] == slug)


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def _signed(path: str, params: dict) -> dict:
    data = BASE + path + "".join(f"{key}{params[key]}" for key in sorted(params))
    signature = base64.b64encode(hmac.new(TOKEN.encode(), data.encode(), hashlib.sha1).digest()).decode()
    return {"content": urlencode(params), "headers": {"X-SignalWire-Signature": signature, "Content-Type": "application/x-www-form-urlencoded"}}


def _count(sql: str, *args) -> int:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        return int(conn.execute(sql, args).fetchone()["n"])


def _texting(owner: TestClient, number: str, quiet_start: str, quiet_end: str) -> None:
    body = {"from_number": number, "quiet_start": quiet_start, "quiet_end": quiet_end, "business_name": "Summit Peak"}
    assert owner.put("/v1/texting/settings", json=body).status_code == 200


def _cleanup() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        summit = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
        conn.execute("DELETE FROM team_sms_thread_routes WHERE phone = %s", (f"1{TECH_PHONE}",))
        conn.execute("DELETE FROM team_member_settings WHERE phone = %s", (f"1{TECH_PHONE}",))
        conn.execute(
            """
            DELETE FROM team_messages
            WHERE body LIKE %s
               OR body IN ('Bring the condenser fan', 'Customer note for the crew', 'Isolation ping from summit', 'On my way')
            """,
            ("%unit is down%",),
        )
        conn.execute(
            """
            DELETE FROM team_sms_thread_routes
            WHERE thread_id IN (
              SELECT t.id FROM team_threads t
              JOIN team_channels c ON c.id = t.entity_id AND t.entity_type = 'channel' AND c.slug = 'roof-crew'
            )
            """
        )
        conn.execute(
            """
            DELETE FROM team_messages
            WHERE thread_id IN (
              SELECT t.id FROM team_threads t
              JOIN team_channels c ON c.id = t.entity_id AND t.entity_type = 'channel' AND c.slug = 'roof-crew'
            )
            """
        )
        conn.execute(
            """
            DELETE FROM team_threads
            WHERE entity_type = 'channel' AND entity_id IN (SELECT id FROM team_channels WHERE slug = 'roof-crew')
            """
        )
        conn.execute("DELETE FROM team_channels WHERE slug = 'roof-crew'")
        conn.execute(
            "UPDATE texting_settings SET from_number = '', quiet_start = '20:00', quiet_end = '08:00' WHERE from_number LIKE %s",
            (f"%{FROM_NUMBER}%",),
        )
        if summit is not None:
            conn.execute("DELETE FROM pilot_outbound_usage WHERE channel = 'sms' AND tenant_id = %s", (summit[0],))
            conn.execute("UPDATE tenant_quotas SET monthly_sms_limit = NULL WHERE tenant_id = %s AND monthly_sms_limit = 1", (summit[0],))
        conn.execute("DELETE FROM sms_messages WHERE phone LIKE %s", (f"%{TECH_PHONE}%",))


@pytest.fixture()
def owner() -> TestClient:
    return _client(OWNER)


@pytest.fixture(autouse=True)
def _restore():
    yield
    _cleanup()


def test_mentions_match_name_handle_role_and_department() -> None:
    riley = TeammateRef("t1", "Riley Brooks", "riley.brooks@summitpeak.example", "technician", department_for("technician"))
    casey = TeammateRef("d1", "Casey Nguyen", "casey.nguyen@summitpeak.example", "dispatcher", department_for("dispatcher"))
    jordan = TeammateRef("o1", "Jordan Hale", "jordan.hale@summitpeak.example", "owner", department_for("owner"))
    other = TeammateRef("o2", "Jordan Hale", "jordan.other@summitpeak.example", "admin", department_for("admin"))
    people = [riley, casey, jordan]
    parser = MentionParser()
    assert parser.mentioned_ids("@riley.brooks the coil is loud", people) == ["t1"]
    assert parser.mentioned_ids("@Riley Brooks check the attic", people) == ["t1"]
    assert parser.mentioned_ids("@field and @dispatch", people) == ["t1", "d1"]
    assert parser.mentioned_ids("@billing", people) == ["o1"]
    assert parser.mentioned_ids("@technician", people) == ["t1"]
    assert parser.mentioned_ids("@jordan", [jordan, other]) == []
    assert parser.mentioned_ids("@jordan.hale", [jordan, other]) == ["o1"]


def test_default_channels_and_an_owner_channel(owner: TestClient) -> None:
    listed = owner.get("/v1/team/channels")
    assert listed.status_code == 200, listed.text
    slugs = [row["slug"] for row in listed.json()["channels"]]
    assert slugs[:4] == ["sales", "dispatch", "field", "billing"]
    assert all(row["kind"] == "department" for row in listed.json()["channels"][:4])
    handles = {row["handle"] for row in listed.json()["people"]}
    assert {"jordan.hale", "casey.nguyen", "riley.brooks"} <= handles
    created = owner.post("/v1/team/channels", json={"name": "Roof crew"})
    assert created.status_code == 201, created.text
    assert created.json()["slug"] == "roof-crew" and created.json()["kind"] == "custom"
    again = owner.post("/v1/team/channels", json={"name": "Roof crew"})
    assert again.status_code == 409
    dispatcher = _client(DISPATCHER)
    assert dispatcher.post("/v1/team/channels", json={"name": "Night desk"}).status_code == 403
    assert "roof-crew" in {row["slug"] for row in dispatcher.get("/v1/team/channels").json()["channels"]}


def test_job_and_customer_threads(owner: TestClient) -> None:
    jobs = owner.get("/v1/jobs").json()["items"]
    customers = owner.get("/v1/sales/customers").json()["customers"]
    if not jobs or not customers:
        pytest.skip("seed data is not loaded")
    job = owner.post(f"/v1/team/threads/job/{jobs[0]['id']}/messages", json={"body": "Bring the condenser fan"})
    assert job.status_code == 201, job.text
    assert job.json()["message"]["source"] == "desk"
    reread = owner.get(f"/v1/team/threads/job/{jobs[0]['id']}/messages")
    assert reread.status_code == 200
    assert reread.json()["messages"][-1]["body"] == "Bring the condenser fan"
    customer = owner.post(f"/v1/team/threads/customer/{customers[0]['id']}/messages", json={"body": "Customer note for the crew"})
    assert customer.status_code == 201, customer.text
    assert owner.get(f"/v1/team/threads/customer/{customers[0]['id']}/messages").json()["messages"][-1]["author_name"] == "Jordan Hale"
    assert owner.get(f"/v1/team/threads/job/{uuid4()}/messages").status_code == 404
    assert owner.post("/v1/team/threads/channel/not-a-uuid/messages", json={"body": "nope"}).status_code == 404


def test_sms_fallback_sends_respects_quiet_hours_and_the_cap(owner: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("northcrest_team.sms.utc_now", lambda: OPEN)
    recorder = RecordingSms()
    monkeypatch.setattr("northcrest_api.intake_routes.sms_provider", lambda: recorder)
    desk = owner.get("/v1/team/channels").json()
    riley = _person(desk["people"], TECH)
    field = _channel(desk["channels"], "field")
    saved = owner.put(f"/v1/team/members/{riley['id']}/sms-fallback", json={"phone": TECH_PHONE, "sms_fallback_enabled": True})
    assert saved.status_code == 200, saved.text
    assert saved.json()["sms_fallback_enabled"] is True and saved.json()["phone"].endswith(TECH_PHONE)
    refused = _client(DISPATCHER).put(
        f"/v1/team/members/{riley['id']}/sms-fallback",
        json={"phone": "7025550101", "sms_fallback_enabled": True},
    )
    assert refused.status_code == 403
    _texting(owner, FROM_NUMBER, "20:00", "08:00")
    sent = owner.post(f"/v1/team/threads/channel/{field['id']}/messages", json={"body": "@riley.brooks the unit is down"})
    assert sent.status_code == 201, sent.text
    message = sent.json()["message"]
    assert message["mentioned_user_ids"] == [riley["id"]]
    assert message["sms"] == [{"user_id": riley["id"], "status": "sent", "reason": "", "provider_id": "SM-team"}]
    assert recorder.sent[0]["to"].endswith(TECH_PHONE)
    assert "mentioned you on #field" in recorder.sent[0]["body"]
    assert "#field" in recorder.sent[0]["body"]

    monkeypatch.setattr("northcrest_team.sms.utc_now", lambda: QUIET)
    quiet = owner.post(f"/v1/team/threads/channel/{field['id']}/messages", json={"body": "@field the unit is down"})
    assert quiet.status_code == 201, quiet.text
    assert quiet.json()["message"]["sms"][0]["reason"] == "quiet_hours"
    assert len(recorder.sent) == 1

    monkeypatch.setattr("northcrest_team.sms.utc_now", lambda: OPEN)
    _texting(owner, "", "20:00", "08:00")
    missing = owner.post(f"/v1/team/threads/channel/{field['id']}/messages", json={"body": "@riley.brooks the unit is down"})
    assert missing.json()["message"]["sms"][0]["reason"] == "no_sending_number"
    assert len(recorder.sent) == 1

    _texting(owner, FROM_NUMBER, "00:00", "00:00")
    _cap(_tenant("summit-peak"))
    capped = owner.post(f"/v1/team/threads/channel/{field['id']}/messages", json={"body": "@riley.brooks the unit is down"})
    assert capped.status_code == 201, capped.text
    assert capped.json()["message"]["sms"][0]["reason"] == "cap_exceeded"
    assert len(recorder.sent) == 1


def test_inbound_teammate_sms_lands_on_the_thread_and_not_a_lead(owner: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("northcrest_team.sms.utc_now", lambda: OPEN)
    monkeypatch.setattr("northcrest_api.intake_routes.sms_provider", lambda: RecordingSms())
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", TOKEN)
    desk = owner.get("/v1/team/channels").json()
    riley = _person(desk["people"], TECH)
    field = _channel(desk["channels"], "field")
    assert owner.put(f"/v1/team/members/{riley['id']}/sms-fallback", json={"phone": TECH_PHONE, "sms_fallback_enabled": True}).status_code == 200
    _texting(owner, FROM_NUMBER, "20:00", "08:00")
    posted = owner.post(f"/v1/team/threads/channel/{field['id']}/messages", json={"body": "@riley.brooks the unit is down"})
    assert posted.json()["message"]["sms"][0]["status"] == "sent"
    before_contacts = _count("SELECT count(*) AS n FROM contacts WHERE regexp_replace(coalesce(phone, ''), '\\D', '', 'g') LIKE %s", f"%{TECH_PHONE}%")
    params = {"From": f"+1{TECH_PHONE}", "To": f"+1{FROM_NUMBER}", "Body": "On my way", "MessageSid": "SM-reply"}
    reply = TestClient(app).post("/v1/webhooks/signalwire/sms", **_signed("/v1/webhooks/signalwire/sms", params))
    assert reply.status_code == 200, reply.text
    assert "<Message>" not in reply.text
    messages = owner.get(f"/v1/team/threads/channel/{field['id']}/messages").json()["messages"]
    inbound = messages[-1]
    assert inbound["body"] == "On my way" and inbound["source"] == "sms" and inbound["author_user_id"] == riley["id"]
    assert _count("SELECT count(*) AS n FROM contacts WHERE regexp_replace(coalesce(phone, ''), '\\D', '', 'g') LIKE %s", f"%{TECH_PHONE}%") == before_contacts
    assert _count("SELECT count(*) AS n FROM sms_messages WHERE regexp_replace(phone, '\\D', '', 'g') LIKE %s", f"%{TECH_PHONE}%") == 0
    assert _count("SELECT count(*) AS n FROM leads WHERE problem = 'On my way'") == 0


def test_team_rows_stay_inside_the_tenant(owner: TestClient) -> None:
    created = owner.post("/v1/team/channels", json={"name": "Roof crew", "tenant_id": _tenant("red-mesa")})
    assert created.status_code == 201, created.text
    channel_id = created.json()["id"]
    posted = owner.post(f"/v1/team/threads/channel/{channel_id}/messages", json={"body": "Isolation ping from summit"})
    assert posted.status_code == 201, posted.text
    other = _client(OTHER)
    assert "roof-crew" not in {row["slug"] for row in other.get("/v1/team/channels").json()["channels"]}
    assert other.get(f"/v1/team/threads/channel/{channel_id}/messages").status_code == 404
    red = _tenant("red-mesa")
    summit = _tenant("summit-peak")
    with tenant_connection(APP, red) as conn:
        seen = conn.execute("SELECT body FROM team_messages WHERE body = 'Isolation ping from summit'").fetchall()
        assert seen == []
        with pytest.raises(InsufficientPrivilege):
            conn.execute(
                "INSERT INTO team_channels (tenant_id, slug, name, kind) VALUES (%s, 'sneak', 'Sneak', 'custom')",
                (summit,),
            )
        conn.rollback()


def _cap(tenant_id: str) -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            """
            INSERT INTO tenant_quotas (tenant_id, monthly_sms_limit)
            VALUES (%s, 1)
            ON CONFLICT (tenant_id) DO UPDATE SET monthly_sms_limit = 1
            """,
            (tenant_id,),
        )
        conn.execute(
            """
            INSERT INTO pilot_outbound_usage (tenant_id, channel, period_start, sent_count)
            VALUES (%s, 'sms', date_trunc('month', now())::date, 1)
            ON CONFLICT (tenant_id, channel, period_start) DO UPDATE SET sent_count = 1
            """,
            (tenant_id,),
        )
