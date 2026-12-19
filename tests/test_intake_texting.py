import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_adapters.meta_graph import parse_leadgen, valid_meta_signature  # noqa: E402
from northcrest_adapters.signalwire_sms import valid_signalwire_signature  # noqa: E402
from northcrest_api.main import app  # noqa: E402
from northcrest_core.consent import QuietHours  # noqa: E402
from northcrest_sales import intake  # noqa: E402
from northcrest_sales.texting import next_open, render  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
TECH = "riley.brooks@summitpeak.example"
BASE = "https://desk.example.test"
TOKEN = "test-signalwire-key"
NUMBER = "3035550100"
SMS_PATH = "/v1/webhooks/signalwire/sms"
STATUS_PATH = "/v1/webhooks/signalwire/status"


def _client(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


@pytest.fixture()
def owner() -> TestClient:
    return _client(OWNER)


@pytest.fixture()
def anon() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", TOKEN)
    monkeypatch.delenv("SIGNALWIRE_PROJECT_ID", raising=False)
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM sms_messages")
        conn.execute("DELETE FROM intake_events")
        conn.execute("DELETE FROM sms_automations")
        conn.execute("UPDATE texting_settings SET from_number = '', quiet_start = '20:00', quiet_end = '08:00', help_reply = ''")
        conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name LIKE 'Intake test%')")
        conn.execute("DELETE FROM consent_records WHERE phone LIKE '+1303555019%'")
        conn.execute("DELETE FROM contacts WHERE full_name LIKE 'Intake test%'")
        conn.execute("DELETE FROM lead_sources WHERE label LIKE 'Intake test%'")


def _source(owner: TestClient, label: str = "Intake test zap") -> dict:
    response = owner.post("/v1/intake/sources", json={"kind": "webhook", "label": label})
    assert response.status_code == 200, response.text
    return response.json()


def _post(anon: TestClient, key: str, body: dict):
    return anon.post("/v1/webhooks/leads", headers={"X-Intake-Key": key}, json=body)


def _lead(**extra) -> dict:
    return {"name": "Intake test Ana", "phone": "(303) 555-0191", "email": "ana.intake@example.test", "problem": "AC not cooling", **extra}


def _open_hours(owner: TestClient) -> None:
    body = {"from_number": NUMBER, "quiet_start": "00:00", "quiet_end": "00:00", "business_name": "Summit Peak"}
    assert owner.put("/v1/texting/settings", json=body).status_code == 200


def _contact_id(name: str = "Intake test Ana") -> str:
    with psycopg.connect(MIGRATE) as conn:
        return str(conn.execute("SELECT id FROM contacts WHERE full_name = %s", (name,)).fetchone()[0])


def _signed(path: str, params: dict) -> dict:
    data = BASE + path + "".join(f"{key}{params[key]}" for key in sorted(params))
    signature = base64.b64encode(hmac.new(TOKEN.encode(), data.encode(), hashlib.sha1).digest()).decode()
    return {"content": urlencode(params), "headers": {"X-SignalWire-Signature": signature, "Content-Type": "application/x-www-form-urlencoded"}}


def _inbound(anon: TestClient, body: str, sid: str):
    params = {"From": "+13035550191", "To": f"+1{NUMBER}", "Body": body, "MessageSid": sid}
    return anon.post(SMS_PATH, **_signed(SMS_PATH, params))


# pure rules -------------------------------------------------------------------------------------


def test_leads_are_cleaned_and_consent_needs_wording() -> None:
    raw = {"name": "Ana", "phone": "(303) 555-0142", "email": "A@X.COM", "sms_consent": True, "consent_text": "I agree to texts"}
    ok = intake.normalize(raw, "web")["lead"]
    assert ok["phone"] == "13035550142" and ok["email"] == "a@x.com" and ok["sms_consent"] is True
    bare = intake.normalize({"name": "Ana", "phone": "3035550142", "sms_consent": True}, "web")["lead"]
    assert bare["sms_consent"] is False and bare["consent_claimed_without_wording"] is True
    assert intake.normalize({"name": "Ana"}, "web")["problems"]
    assert intake.normalize({"phone": "12"}, "web")["problems"]


def test_meta_form_answers_become_a_lead_and_consent_is_only_an_explicit_yes() -> None:
    items = [
        {"name": "full_name", "values": ["Ana B"]},
        {"name": "Which option do you prefer?", "values": ["Install"]},
        {"name": "phone_number", "values": ["+13035550142"]},
    ]
    fields = intake.meta_fields({"field_data": items})
    assert fields["full_name"] == "Ana B" and "Which option" in fields["problem"] and "sms_consent" not in fields
    agreed = intake.meta_fields({"field_data": [{"name": "text_message_consent", "values": ["I agree to receive text messages"]}]})
    assert agreed["sms_consent"] == "true" and "text_message_consent" in agreed["consent_text"]


def test_messages_fill_in_names_and_wait_out_quiet_hours() -> None:
    assert render("Hi {first_name}, {company}", "Ana Brooks", "Summit Peak") == "Hi Ana, Summit Peak"
    assert render("Hi {first_name}", "", "x") == "Hi there"
    quiet = QuietHours(datetime(2000, 1, 1, 20, 0).time(), datetime(2000, 1, 1, 8, 0).time())
    night = datetime(2026, 12, 18, 6, 0, tzinfo=timezone.utc)  # 10pm in Los Angeles the day before
    assert next_open(night, "America/Los_Angeles", quiet) == datetime(2026, 12, 18, 16, 0, tzinfo=timezone.utc)
    noon = datetime(2026, 12, 18, 20, 0, tzinfo=timezone.utc)
    assert next_open(noon, "America/Los_Angeles", quiet) == noon


def test_signatures_are_checked_not_trusted() -> None:
    body = b'{"entry":[]}'
    good = "sha256=" + hmac.new(b"secret", body, hashlib.sha256).hexdigest()
    assert valid_meta_signature("secret", body, good)
    assert not valid_meta_signature("secret", body + b" ", good)
    assert not valid_meta_signature("", body, good)
    params = {"From": "+13035550191", "Body": "hi"}
    sent = _signed("/x", params)["headers"]["X-SignalWire-Signature"]
    assert valid_signalwire_signature(TOKEN, BASE + "/x", params, sent)
    assert not valid_signalwire_signature(TOKEN, BASE + "/x", {**params, "Body": "yo"}, sent)
    change = {"field": "leadgen", "value": {"leadgen_id": "L1", "page_id": "9", "form_id": "F"}}
    payload = {"entry": [{"id": "9", "changes": [change, {"field": "other", "value": {}}]}]}
    assert parse_leadgen(payload) == [{"page_id": "9", "leadgen_id": "L1", "form_id": "F", "ad_id": "", "created_time": None}]


# the signed webhook ------------------------------------------------------------------------------------


def test_a_lead_arrives_once_and_a_wrong_key_is_refused(owner: TestClient, anon: TestClient) -> None:
    made = _source(owner)
    assert made["key"].startswith("nci_")
    assert _post(anon, "nci_wrong", _lead()).status_code == 401
    assert anon.post("/v1/webhooks/leads", json=_lead()).status_code == 401
    first = _post(anon, made["key"], _lead())
    assert first.status_code == 200 and first.json()["outcome"] == "created"
    again = _post(anon, made["key"], _lead())
    assert again.json() == {"outcome": "duplicate", "lead_id": first.json()["lead_id"]}
    bad = _post(anon, made["key"], {"name": "Intake test Nobody"})
    assert bad.status_code == 422 and "no usable phone" in bad.json()["detail"]
    board = owner.get("/v1/intake/sources").json()
    row = next(item for item in board["sources"] if item["id"] == made["id"])
    assert row["created_count"] == 1 and row["rejected_count"] == 1 and "key_hash" not in row
    assert {event["outcome"] for event in board["events"]} >= {"created", "duplicate", "rejected"}


def test_rotating_a_key_ends_the_old_one_and_turning_a_source_off_stops_it(owner: TestClient, anon: TestClient) -> None:
    made = _source(owner)
    new = owner.post(f"/v1/intake/sources/{made['id']}/rotate").json()
    assert _post(anon, made["key"], _lead()).status_code == 401
    assert _post(anon, new["key"], _lead()).status_code == 200
    owner.post(f"/v1/intake/sources/{made['id']}/active", json={"active": False})
    assert _post(anon, new["key"], _lead(phone="3035550192", email="b.intake@example.test")).status_code == 401


def test_only_an_owner_changes_sources_and_technicians_see_nothing(owner: TestClient) -> None:
    assert _client(DISPATCHER).post("/v1/intake/sources", json={"kind": "webhook", "label": "Intake test x"}).status_code == 403
    assert _client(DISPATCHER).get("/v1/intake/sources").status_code == 200
    assert _client(TECH).get("/v1/intake/sources").status_code == 403
    assert owner.post("/v1/intake/sources", json={"kind": "meta", "label": "Intake test meta", "page_id": ""}).status_code == 400


# texting and consent ------------------------------------------------------------------------------------


def test_no_one_is_texted_without_consent_and_the_form_wording_is_kept(owner: TestClient, anon: TestClient) -> None:
    _open_hours(owner)
    key = _source(owner)["key"]
    _post(anon, key, _lead())
    refused = owner.post(f"/v1/texting/threads/{_contact_id()}/send", json={"body": "Hello"})
    assert refused.status_code == 400 and "No texting consent" in refused.json()["detail"]
    claimed = _lead(name="Intake test Bo", phone="3035550193", email="bo.intake@example.test", sms_consent=True)
    assert _post(anon, key, claimed).status_code == 200
    assert owner.post(f"/v1/texting/threads/{_contact_id('Intake test Bo')}/send", json={"body": "Hello"}).status_code == 400
    wording = "By submitting you agree to receive texts from Summit Peak"
    agreed = _lead(name="Intake test Cy", phone="3035550194", email="cy.intake@example.test", sms_consent=True, consent_text=wording)
    _post(anon, key, agreed)
    sent = owner.post(f"/v1/texting/threads/{_contact_id('Intake test Cy')}/send", json={"body": "Hello Cy"})
    assert sent.status_code == 200 and sent.json()["message"] == "Text sent"
    thread = sent.json()["thread"]
    assert thread["consent"]["state"] == "granted" and thread["consent"]["history"][0]["evidence"] == wording
    assert [m["status"] for m in thread["messages"]] == ["sent"]


def test_stop_ends_texting_and_start_brings_it_back(owner: TestClient, anon: TestClient) -> None:
    _open_hours(owner)
    key = _source(owner)["key"]
    _post(anon, key, _lead(sms_consent=True, consent_text="I agree to texts"))
    cid = _contact_id()
    assert _inbound(anon, "STOP", "SM1").status_code == 200
    refused = owner.post(f"/v1/texting/threads/{cid}/send", json={"body": "Hello"})
    assert refused.status_code == 400 and "stop texting" in refused.json()["detail"]
    assert _inbound(anon, "start", "SM2").status_code == 200
    assert owner.post(f"/v1/texting/threads/{cid}/send", json={"body": "Hello again"}).status_code == 200
    assert _inbound(anon, "STOP", "SM3").status_code == 200
    kept = owner.get(f"/v1/texting/threads/{cid}").json()
    assert kept["consent"]["state"] == "stopped"
    assert [m["body"] for m in kept["messages"] if m["direction"] == "in"] == ["STOP", "start", "STOP"]


def test_a_new_form_cannot_undo_a_stop(owner: TestClient, anon: TestClient) -> None:
    _open_hours(owner)
    key = _source(owner)["key"]
    _post(anon, key, _lead(sms_consent=True, consent_text="I agree"))
    cid = _contact_id()
    _inbound(anon, "STOP", "SMSTOP1")
    again = _post(anon, key, _lead(problem="Second request", sms_consent=True, consent_text="I agree"))
    assert again.json()["outcome"] == "created"
    assert owner.get(f"/v1/texting/threads/{cid}").json()["consent"]["state"] == "stopped"


def test_signalwire_webhooks_need_a_valid_signature(anon: TestClient) -> None:
    assert anon.post(SMS_PATH, content="From=%2B1&Body=hi", headers={"X-SignalWire-Signature": "nope"}).status_code == 403
    assert anon.post(STATUS_PATH, content="MessageSid=x", headers={"X-SignalWire-Signature": "nope"}).status_code == 403


def _quiet_window_now() -> tuple[str, str]:
    """A two-hour quiet window around now in the company zone. 00:00-23:59 ends at 23:59, so that minute is not quiet."""
    local = datetime.now(ZoneInfo("America/Los_Angeles"))
    start = (local - timedelta(hours=1)).strftime("%H:%M")
    end = (local + timedelta(hours=1)).strftime("%H:%M")
    return start, end


def test_quiet_hours_hold_a_text_until_they_end(owner: TestClient, anon: TestClient) -> None:
    quiet_start, quiet_end = _quiet_window_now()
    owner.put("/v1/texting/settings", json={"from_number": NUMBER, "quiet_start": quiet_start, "quiet_end": quiet_end})
    key = _source(owner)["key"]
    _post(anon, key, _lead(sms_consent=True, consent_text="I agree"))
    held = owner.post(f"/v1/texting/threads/{_contact_id()}/send", json={"body": "Hello"}).json()
    assert held["message"].startswith("Held until quiet hours end")
    assert held["thread"]["messages"][0]["status"] == "queued"


def test_automatic_texts_only_go_to_people_who_agreed_and_only_once(owner: TestClient, anon: TestClient) -> None:
    _open_hours(owner)
    key = _source(owner)["key"]
    rule = {"enabled": True, "delay_minutes": 0, "body": "Hi {first_name}, {company} here. Reply STOP to opt out."}
    assert owner.put("/v1/texting/automations/new_lead", json=rule).status_code == 200
    _post(anon, key, _lead(sms_consent=True, consent_text="I agree to texts"))
    _post(anon, key, _lead(name="Intake test Dee", phone="3035550195", email="dee.intake@example.test"))
    agreed = owner.get(f"/v1/texting/threads/{_contact_id()}").json()["messages"]
    assert [(m["status"], m["automation_key"]) for m in agreed] == [("sent", "new_lead")]
    assert agreed[0]["body"] == "Hi Intake, Summit Peak here. Reply STOP to opt out."
    quiet = owner.get(f"/v1/texting/threads/{_contact_id('Intake test Dee')}").json()["messages"]
    assert [(m["status"], m["block_reason"]) for m in quiet] == [("blocked", "no_consent")]
    assert owner.post("/v1/texting/run").json()["queued"] == 0


def test_automation_edits_are_checked_and_owner_only(owner: TestClient) -> None:
    owner.get("/v1/texting/status")
    assert owner.put("/v1/texting/automations/new_lead", json={"enabled": True, "body": "Hi {nickname}"}).status_code == 400
    assert owner.put("/v1/texting/automations/new_lead", json={"enabled": True, "body": ""}).status_code == 400
    assert owner.put("/v1/texting/automations/nope", json={"enabled": True, "body": "Hi"}).status_code == 404
    assert _client(DISPATCHER).put("/v1/texting/automations/new_lead", json={"enabled": True, "body": "Hi"}).status_code == 403
    assert owner.put("/v1/texting/settings", json={"from_number": "12"}).status_code == 400
    status = owner.get("/v1/texting/status").json()
    assert status["provider"] == "mock" and status["live"] is False and "nothing is sent" in status["note"]
    assert {item["key"] for item in status["automations"]} == {"new_lead", "follow_up"}
    assert all(item["enabled"] is False for item in status["automations"])


def test_delivery_receipts_update_the_message(owner: TestClient, anon: TestClient) -> None:
    _open_hours(owner)
    key = _source(owner)["key"]
    _post(anon, key, _lead(sms_consent=True, consent_text="I agree"))
    cid = _contact_id()
    owner.post(f"/v1/texting/threads/{cid}/send", json={"body": "Hello"})
    with psycopg.connect(MIGRATE) as conn:
        sid = conn.execute("SELECT provider_id FROM sms_messages WHERE direction = 'out'").fetchone()[0]
    ok = anon.post(STATUS_PATH, **_signed(STATUS_PATH, {"MessageSid": sid, "MessageStatus": "delivered"}))
    assert ok.status_code == 204
    assert owner.get(f"/v1/texting/threads/{cid}").json()["messages"][0]["status"] == "delivered"


# Meta lead ads ----------------------------------------------------------------------------------------------


def _meta_post(anon: TestClient, secret: str, payload: dict):
    raw = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return anon.post("/v1/webhooks/meta", content=raw, headers={"X-Hub-Signature-256": signature})


def _leadgen(page: str, lead_id: str) -> dict:
    value = {"leadgen_id": lead_id, "page_id": page, "form_id": "F1"}
    return {"entry": [{"id": page, "changes": [{"field": "leadgen", "value": value}]}]}


def test_meta_leads_arrive_through_a_verified_webhook(owner: TestClient, anon: TestClient, monkeypatch) -> None:
    assert anon.get("/v1/webhooks/meta?hub.mode=subscribe&hub.verify_token=v&hub.challenge=1").status_code == 503
    monkeypatch.setenv("META_APP_SECRET", "appsecret")
    monkeypatch.setenv("META_VERIFY_TOKEN", "verifyme")
    monkeypatch.setenv("META_PAGE_ACCESS_TOKEN", "pagetoken")
    assert anon.get("/v1/webhooks/meta?hub.mode=subscribe&hub.verify_token=verifyme&hub.challenge=42").text == "42"
    assert anon.get("/v1/webhooks/meta?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=42").status_code == 403
    added = owner.post("/v1/intake/sources", json={"kind": "meta", "label": "Intake test meta", "page_id": "PAGE1900"})
    assert added.status_code == 200
    graph = {
        "campaign_name": "Spring tune-up",
        "field_data": [
            {"name": "full_name", "values": ["Intake test Meta Mia"]},
            {"name": "phone_number", "values": ["+13035550196"]},
            {"name": "email", "values": ["mia.intake@example.test"]},
            {"name": "What do you need?", "values": ["Furnace tune-up"]},
            {"name": "sms_consent", "values": ["I agree to receive text messages"]},
        ],
    }
    monkeypatch.setattr("northcrest_api.intake_routes.fetch_lead", lambda config, leadgen_id: graph)
    event = _leadgen("PAGE1900", "LG1")
    assert anon.post("/v1/webhooks/meta", json=event).status_code == 403
    assert _meta_post(anon, "appsecret", event).json() == {"received": 1}
    assert _meta_post(anon, "appsecret", event).json() == {"received": 1}
    assert _meta_post(anon, "appsecret", _leadgen("OTHER", "LG2")).json() == {"received": 0}
    with psycopg.connect(MIGRATE) as conn:
        rows = conn.execute("SELECT source, campaign, problem, external_id FROM leads WHERE external_id = 'meta:LG1'").fetchall()
        consent = conn.execute("SELECT granted, source, evidence FROM consent_records WHERE phone = '+13035550196'").fetchall()
    assert rows == [("meta", "Spring tune-up", "What do you need?: Furnace tune-up", "meta:LG1")]
    assert consent == [(True, "meta", "Meta lead form answer to 'sms_consent': I agree to receive text messages")]
    outcomes = [e["outcome"] for e in owner.get("/v1/intake/sources").json()["events"]]
    assert outcomes.count("created") == 1 and "duplicate" in outcomes
