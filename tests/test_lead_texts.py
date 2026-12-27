"""A new lead (web form, entered by staff, or the phone receptionist) gets a text that restates the visit, once, and only with consent."""

import os
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402
from northcrest_sales.texting import ASK_DAY, render, visit_sentence  # noqa: E402

from staff_login import StaffLogin  # noqa: E402
from test_voice import CALLER, ROOT  # noqa: E402,F401
from test_voice import _post as voice_post
from test_voice import _setup as voice_setup

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
TECH = "riley.brooks@summitpeak.example"
NUMBER = "3035550188"
PHONE = "(303) 555-0192"
NAME = "Lead text test Ana"


def _login(email: str) -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)}).status_code == 200
    return client


@pytest.fixture()
def owner() -> TestClient:
    return _login(OWNER)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://desk.example.test")
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", "test-signalwire-key")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "")
    monkeypatch.delenv("SIGNALWIRE_PROJECT_ID", raising=False)

    def wipe() -> None:
        with psycopg.connect(MIGRATE, autocommit=True) as conn:
            people = "SELECT id FROM contacts WHERE full_name LIKE 'Lead text test%' OR phone LIKE '%303555019%' OR phone = '+13035550123'"
            conn.execute(f"DELETE FROM sms_messages WHERE contact_id IN ({people}) OR phone LIKE '%303555019%' OR phone LIKE '%3035550123'")  # noqa: S608
            conn.execute(f"DELETE FROM appointments WHERE contact_id IN ({people})")  # noqa: S608
            conn.execute(f"DELETE FROM leads WHERE contact_id IN ({people})")  # noqa: S608
            conn.execute(f"DELETE FROM contacts WHERE id IN ({people})")  # noqa: S608
            conn.execute("DELETE FROM consent_records WHERE phone LIKE '+1303555019%' OR phone = '+13035550123'")
            conn.execute("DELETE FROM intake_events WHERE kind IN ('manual', 'phone')")
            conn.execute("DELETE FROM leads WHERE external_id LIKE 'call:CAtest%'")
            conn.execute("DELETE FROM call_logs WHERE call_sid LIKE 'CAtest%'")
            conn.execute("DELETE FROM sms_automations")
            conn.execute("DELETE FROM lead_forms WHERE name LIKE 'Lead text test%'")
            conn.execute("UPDATE texting_settings SET from_number = '', quiet_start = '20:00', quiet_end = '08:00'")
            conn.execute("UPDATE voice_settings SET enabled = false, transfer_number = ''")

    wipe()
    yield
    wipe()


def _turn_on(owner: TestClient) -> None:
    owner.put("/v1/texting/settings", json={"from_number": NUMBER, "quiet_start": "00:00", "quiet_end": "00:00", "business_name": "Summit Peak"})
    for item in owner.get("/v1/texting/status").json()["automations"]:
        if item["key"] in ("new_lead", "booked"):
            body = {"body": item["body"], "delay_minutes": 0, "enabled": True}
            assert owner.put(f"/v1/texting/automations/{item['key']}", json=body).status_code == 200


def _technician() -> str:
    with psycopg.connect(MIGRATE) as conn:
        return str(conn.execute("SELECT id FROM technicians WHERE deleted_at IS NULL AND active ORDER BY full_name LIMIT 1").fetchone()[0])


def _later(days: int = 3, hour: int = 15) -> str:
    when = datetime.now(timezone.utc).replace(hour=hour, minute=0, second=0, microsecond=0) + timedelta(days=days)
    return when.isoformat()


def _texts() -> list[tuple]:
    with psycopg.connect(MIGRATE) as conn:
        return conn.execute(
            "SELECT automation_key, status, body FROM sms_messages WHERE direction = 'out' "
            "AND (phone LIKE '%303555019%' OR phone LIKE '%3035550123') ORDER BY created_at"
        ).fetchall()


def _add(owner: TestClient, **extra):
    body = {"name": NAME, "phone": PHONE, "problem": "AC not cooling", "sms_consent": True, **extra}
    return owner.post("/v1/leads", json=body)


def test_the_visit_sentence_and_the_default_wording() -> None:
    assert visit_sentence(None, "America/Denver") == ASK_DAY
    visit = {"starts_at": datetime(2026, 12, 29, 17, 0, tzinfo=timezone.utc), "technician_name": "Riley Brooks"}
    assert visit_sentence(visit, "America/Denver") == "Your visit is booked for Tuesday, December 29 at 10:00 AM with Riley."
    assert render("Hi {first_name}. {next_step}", "Ana Cole", "Summit", ASK_DAY) == f"Hi Ana. {ASK_DAY}"


def test_a_lead_entered_with_a_visit_gets_one_text_that_states_the_visit(owner: TestClient) -> None:
    _turn_on(owner)
    response = _add(owner, visit_at=_later(), technician_id=_technician())
    assert response.status_code == 200, response.text
    assert response.json()["message"] == "Lead added and visit booked"
    texts = _texts()
    assert len(texts) == 1
    key, status, body = texts[0]
    assert (key, status) == ("new_lead", "sent")
    assert "Your visit is booked for" in body and "Summit Peak" in body and body.endswith("Reply STOP to opt out.")
    owner.post("/v1/texting/run")
    assert len(_texts()) == 1  # running again sends nothing more


def test_a_lead_without_a_visit_is_asked_for_a_day_then_told_the_booking_once(owner: TestClient) -> None:
    _turn_on(owner)
    lead_id = _add(owner).json()["lead_id"]
    assert [(key, status) for key, status, _ in _texts()] == [("new_lead", "sent")]
    assert ASK_DAY in _texts()[0][2]
    booked = owner.post(f"/v1/leads/{lead_id}/visit", json={"starts_at": _later(), "technician_id": _technician()})
    assert booked.status_code == 200, booked.text
    assert [key for key, _, _ in _texts()] == ["new_lead", "booked"]
    assert "Your visit is booked for" in _texts()[1][2]
    owner.post(f"/v1/leads/{lead_id}/visit", json={"starts_at": _later(5), "technician_id": _technician()})
    owner.post("/v1/texting/run")
    assert [key for key, _, _ in _texts()] == ["new_lead", "booked"]  # one confirmation per lead


def test_no_consent_means_no_text(owner: TestClient) -> None:
    _turn_on(owner)
    assert _add(owner, sms_consent=False, visit_at=_later(), technician_id=_technician()).status_code == 200
    assert [(key, status) for key, status, _ in _texts()] == [("new_lead", "blocked")]


def test_booking_rules_are_plain_and_enforced(owner: TestClient) -> None:
    lead_id = _add(owner).json()["lead_id"]
    tech = _technician()
    assert owner.post(f"/v1/leads/{lead_id}/visit", json={"starts_at": _later(), "technician_id": tech}).status_code == 200
    clash = owner.post(f"/v1/leads/{lead_id}/visit", json={"starts_at": _later(), "technician_id": tech})
    assert clash.status_code == 400 and "already booked" in clash.text
    past = owner.post(f"/v1/leads/{lead_id}/visit", json={"starts_at": "2020-01-01T10:00:00Z", "technician_id": tech})
    assert past.status_code == 400 and "not happened yet" in past.text
    assert owner.post(f"/v1/leads/{lead_id}/visit", json={"starts_at": _later(9), "technician_id": "nope"}).status_code == 400
    assert owner.post(f"/v1/leads/{lead_id}/visit", json={"starts_at": "soon", "technician_id": tech}).status_code == 400
    assert _add(owner, visit_at=_later(8)).status_code == 400  # a visit time needs a person to send
    assert owner.post("/v1/leads", json={"phone": PHONE}).status_code == 400  # a name is needed


def test_only_the_office_can_add_leads_or_book(owner: TestClient) -> None:
    tech = _login(TECH)
    assert tech.post("/v1/leads", json={"name": NAME, "phone": PHONE}).status_code == 403
    assert tech.get("/v1/leads/options").status_code == 403
    assert TestClient(app).post("/v1/leads", json={"name": NAME, "phone": PHONE}).status_code == 401
    assert owner.get("/v1/leads/options").json()["technicians"]


def test_a_web_form_records_the_ticked_consent_and_texts(owner: TestClient) -> None:
    _turn_on(owner)
    form = owner.post("/v1/forms", json={"name": "Lead text test form", "source": "lead text test web", "offer_updates": False, "ask_phone": True}).json()
    page = TestClient(app).get(f"/v1/f/{form['token']}").text
    assert "sms_consent" in page and "Placeholder: counsel to review" in page
    sent = TestClient(app).post(f"/v1/f/{form['token']}", data={"name": NAME, "phone": PHONE, "message": "Fence repair", "sms_consent": "1"})
    assert sent.status_code == 200
    assert [(key, status) for key, status, _ in _texts()] == [("new_lead", "sent")]
    unticked = TestClient(app).post(f"/v1/f/{form['token']}", data={"name": f"{NAME} B", "phone": "(303) 555-0193", "message": "Gate"})
    assert unticked.status_code == 200
    with psycopg.connect(MIGRATE) as conn:
        granted = conn.execute("SELECT phone FROM consent_records WHERE phone LIKE '+1303555019%' AND granted").fetchall()
    assert [row[0] for row in granted] == ["+13035550192"]


def test_a_confirmed_call_gets_a_text_and_an_unconfirmed_call_does_not(owner: TestClient) -> None:
    _turn_on(owner)
    open_hours = {"from_number": "3035550177", "quiet_start": "00:00", "quiet_end": "00:00", "business_name": "Summit Peak"}
    owner.put("/v1/texting/settings", json=open_hours)
    voice_setup(owner)
    owner.put("/v1/texting/settings", json=open_hours)
    for item in owner.get("/v1/texting/status").json()["automations"]:
        if item["key"] == "new_lead":
            owner.put("/v1/texting/automations/new_lead", json={"body": item["body"], "delay_minutes": 0, "enabled": True})
    opening = voice_post(ROOT, {"CallSid": "CAtest1"})
    assert "text this number a confirmation" not in opening.text
    heard = ""
    for said in ["my air conditioner stopped cooling", "Dana Reyes", "42 Maple Street 80301", "yes that is right"]:
        heard = voice_post(ROOT + "/turn", {"CallSid": "CAtest1", "SpeechResult": said}).text
    assert "<Hangup/>" in heard
    assert [(key, status) for key, status, _ in _texts()] == [("new_lead", "sent")]
    # a caller who never confirms is not texted
    for said in ["no heat", "Lee Park", "9 Elm 80302", "no", "no heat", "Lee Park", "9 Elm 80302", "no"]:
        voice_post(ROOT + "/turn", {"CallSid": "CAtest2", "SpeechResult": said, "From": "+13035550194"})
    assert all(status != "sent" for _, status, _ in _texts()[1:])


def test_the_worker_sends_what_is_due_without_anyone_opening_the_app(owner: TestClient) -> None:
    from northcrest_adapters.signalwire_sms import MockSms
    from northcrest_worker import texting

    owner.put("/v1/texting/settings", json={"from_number": NUMBER, "quiet_start": "00:00", "quiet_end": "00:00", "business_name": "Summit Peak"})
    assert _add(owner).status_code == 200  # automations are off, so nothing goes out yet
    assert _texts() == []
    _turn_on(owner)
    sent = texting.run_once(
        os.environ.get("DATABASE_URL_WORKER", "postgresql://northcrest_worker:northcrest_worker@localhost:5432/northcrest"), provider=MockSms()
    )
    assert sent >= 1
    assert [(key, status) for key, status, _ in _texts()] == [("new_lead", "sent")]
