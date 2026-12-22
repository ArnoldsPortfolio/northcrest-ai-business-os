"""Phone receptionist booking. The shell stays deterministic. Slots and visits are the company's own rows."""

import ast
import base64
import hashlib
import hmac
import os
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_db.session import tenant_connection
from northcrest_sales.voice import VoiceService
from northcrest_sales.voice_agent import TOOL_SPECS, ReceptionistAgent, ReceptionistModel, ReceptionistModelDown, receptionist_model_from_env
from northcrest_sales.voice_booking import VoiceBooking
from northcrest_sales.voice_intent import classify, parse_preference
from northcrest_workflows.flows.voice import _TOOLS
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
RED_OWNER = "taylor.ortiz@redmesa.example"
BASE = "https://desk.example.test"
TOKEN = "test-signalwire-key"
NUMBER = "3035550177"
RED_NUMBER = "7205550148"
CALLER = "+13035550123"
RED_CALLER = "+17205550111"
ROOT = "/v1/webhooks/signalwire/voice"
ZONE = ZoneInfo("America/Los_Angeles")
FIXED = datetime(2026, 12, 14, 18, 0, tzinfo=timezone.utc)
SERVICE = "voice booking furnace"

_SALES = Path("packages/sales/northcrest_sales")
_FORBIDDEN = (
    "northcrest_assistant.service",
    "northcrest_assistant.tools",
    "northcrest_assistant.live_turn",
    "northcrest_invoicing",
    "northcrest_assistant.calendar_intake",
)


class _Store:
    def __init__(self, transfer: str = "") -> None:
        self.settings_row = {
            "enabled": True,
            "transfer_number": transfer,
            "open_start": time(8, 0),
            "open_end": time(18, 0),
            "open_days": "1,2,3,4,5,6,7",
            "greeting": "",
            "after_hours_message": "",
            "emergency_words": "gas leak,smell gas,smoke,fire,flood",
        }
        self.tenant_row = {"id": "tenant-summit", "name": "Summit Peak", "timezone": "America/Los_Angeles"}
        self.calls: dict[str, dict] = {}

    def settings(self) -> dict:
        return self.settings_row

    def tenant(self) -> dict:
        return self.tenant_row

    def texting_number(self) -> str:
        return "3035550177"

    def call(self, sid: str) -> dict | None:
        return self.calls.get(sid)

    def open_call(self, sid: str, caller: str, to: str, after_hours: bool) -> dict:
        self.calls[sid] = {
            "from_number": caller,
            "to_number": to,
            "after_hours": after_hours,
            "step": 0,
            "misses": 0,
            "answers": [],
            "outcome": "started",
            "urgent": False,
            "lead_id": None,
        }
        return self.calls[sid]

    def update_call(self, sid: str, **fields) -> None:
        self.calls[sid].update(fields)

    def faq(self, _question: str) -> list[str]:
        return ["Furnaces are serviced on weekdays.", "A diagnostic is 89.00 dollars."]


class _Intake:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def ingest(self, _source_id, _kind, raw, _source_name, campaign: str = "", external_id: str = "") -> dict:
        _ = campaign
        self.rows.append({**raw, "external_id": external_id})
        return {"outcome": "created", "lead_id": "lead-1", "reason": ""}


class _Calendar:
    def __init__(self, techs: list[dict], busy: list[dict] | None = None) -> None:
        self.techs = techs
        self.busy = busy or []
        self.visits: list[dict] = []
        self.active = {tech["id"] for tech in techs}

    def active_technicians(self) -> list[dict]:
        return [tech for tech in self.techs if tech["id"] in self.active]

    def busy_between(self, _start, _end) -> list[dict]:
        return self.busy

    def technician_active(self, technician_id: str) -> bool:
        return technician_id in self.active

    def contact_for_lead(self, lead_id: str) -> str | None:
        return "contact-1" if lead_id else None

    def insert_visit(self, contact_id, technician_id, starts, ends, title) -> dict | None:
        if technician_id not in self.active:
            return None
        for row in self.visits:
            overlaps = row["technician_id"] == technician_id and row["starts_at"] < ends and row["ends_at"] > starts
            if overlaps:
                return None
        saved = {"appointment_id": f"apt-{len(self.visits) + 1}", "job_id": f"job-{len(self.visits) + 1}"}
        self.visits.append({"technician_id": technician_id, "starts_at": starts, "ends_at": ends, "title": title, "contact_id": contact_id, **saved})
        return saved


class _Down:
    def __init__(self) -> None:
        self.called = False

    def speak(self, *_args, **_kwargs) -> str:
        self.called = True
        raise TimeoutError("model timed out")


class _Port:
    def __init__(self, actions: list[dict]) -> None:
        self._actions = list(actions)
        self.seen = 0

    def respond(self, _request):
        from northcrest_assistant.schemas import ModelReply, ToolCall

        self.seen += 1
        action = self._actions.pop(0)
        if action.get("type") == "final":
            return ModelReply(text=action.get("text") or "", tool_calls=(), model="mock", input_tokens=0, output_tokens=0, failed=False)
        return ModelReply(
            text="",
            tool_calls=(ToolCall(name=action["name"], arguments=action.get("arguments") or {}, call_id="call-1"),),
            model="mock",
            input_tokens=0,
            output_tokens=0,
            failed=False,
        )


def _techs() -> list[dict]:
    return [
        {"id": "tech-hvac", "full_name": "Ada Booking", "skills": ["hvac"]},
        {"id": "tech-plumb", "full_name": "Quinn Booking", "skills": ["plumbing"]},
    ]


def _service(calendar: _Calendar, transfer: str = "", agent=None, now=None) -> tuple[VoiceService, _Store, _Intake]:
    store, intake = _Store(transfer), _Intake()
    moment = now or FIXED

    def clock() -> datetime:
        return moment

    booking = VoiceBooking(calendar, now=clock)
    return VoiceService(store, intake, booking=booking, agent=agent, now=clock), store, intake


def _booked_walk(service: VoiceService) -> str:
    service.answer("CA1", CALLER, "+13035550177")
    assert "your name" in service.turn("CA1", "I need to book an appointment")
    assert "help with" in service.turn("CA1", "Dana Reyes")
    assert "day and time" in service.turn("CA1", SERVICE)
    offered = service.turn("CA1", "tomorrow morning")
    assert "Say 1" in offered
    return service.turn("CA1", "1")


def test_allowlist_is_the_receptionist_tools_only() -> None:
    names = {spec.name for spec in TOOL_SPECS}
    assert names == set(_TOOLS)
    forbidden = {"list_invoices", "sales_summary", "fleet_counts", "send_invoice", "make_payment", "list_customers", "inbox"}
    assert not names & forbidden
    for path in _SALES.glob("voice*.py"):
        tree = ast.parse(path.read_text())
        modules = [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
        assert not any(name.startswith(_FORBIDDEN) or name in _FORBIDDEN for name in modules)


def test_slot_search_skips_a_busy_hour_and_keeps_the_skill() -> None:
    busy_start = datetime(2026, 12, 15, 8, 0, tzinfo=ZONE)
    calendar = _Calendar(_techs(), [{"technician_id": "tech-hvac", "starts_at": busy_start, "ends_at": busy_start + timedelta(hours=1)}])
    booking = VoiceBooking(calendar, now=lambda: FIXED)
    settings = {"open_start": time(8, 0), "open_end": time(18, 0), "open_days": "1,2,3,4,5,6,7"}
    slots = booking.search("furnace repair", "tomorrow morning", settings, "America/Los_Angeles")
    assert slots and all(slot.technician_id == "tech-hvac" for slot in slots)
    assert slots[0].starts_at.astimezone(ZONE).hour == 9
    assert "9" in slots[0].label
    assert not slots[0].widened


def test_a_time_outside_office_hours_widens_once() -> None:
    booking = VoiceBooking(_Calendar(_techs()), now=lambda: FIXED)
    settings = {"open_start": time(8, 0), "open_end": time(18, 0), "open_days": "1,2,3,4,5,6,7"}
    slots = booking.search("furnace", "tomorrow at 3 am", settings, "America/Los_Angeles")
    assert slots and slots[0].widened
    assert slots[0].starts_at.astimezone(ZONE).hour >= 8


def test_booking_refuses_a_foreign_technician_and_a_second_hold() -> None:
    calendar = _Calendar(_techs())
    booking = VoiceBooking(calendar, now=lambda: FIXED)
    slot = {"technician_id": "tech-other", "starts_at": "2026-12-15T16:00:00+00:00", "ends_at": "2026-12-15T17:00:00+00:00"}
    assert booking.book(slot, "contact-1", SERVICE)["reason"] == "technician"
    offered = booking.search("furnace", "tomorrow morning", {"open_start": time(8), "open_end": time(18), "open_days": "1,2,3,4,5,6,7"}, "America/Los_Angeles")[
        0
    ]
    first = booking.book(offered.public(), "contact-1", SERVICE)
    second = booking.book(offered.public(), "contact-2", SERVICE)
    assert first["ok"] is True and second["ok"] is False and second["reason"] == "conflict"
    assert len(calendar.visits) == 1


def test_no_technicians_falls_back_to_a_callback_lead() -> None:
    calendar = _Calendar([])
    service, store, intake = _service(calendar)
    service.answer("CA1", CALLER, "+13035550177")
    service.turn("CA1", "I need to book an appointment")
    service.turn("CA1", "Dana Reyes")
    service.turn("CA1", SERVICE)
    done = service.turn("CA1", "tomorrow morning")
    assert "call you back" in done and "<Hangup/>" in done
    assert store.calls["CA1"]["outcome"] == "lead_saved"
    assert intake.rows and calendar.visits == []


def test_script_books_the_offered_slot_and_saves_the_lead() -> None:
    calendar = _Calendar(_techs())
    service, store, intake = _service(calendar)
    done = _booked_walk(service)
    assert "You are booked" in done and SERVICE in done and "<Hangup/>" in done
    assert calendar.visits[0]["technician_id"] == "tech-hvac"
    assert calendar.visits[0]["contact_id"] == "contact-1"
    assert intake.rows[0]["name"] == "Dana Reyes"
    assert store.calls["CA1"]["lead_id"] == "lead-1"


def test_emergency_and_a_person_transfer_before_the_model() -> None:
    agent = _Down()
    service, store, _intake = _service(_Calendar(_techs()), transfer="+13035550199", agent=agent)
    service.answer("CA1", CALLER, "+13035550177")
    urgent = service.turn("CA1", "I need to book an appointment but I smell gas")
    assert "<Dial" in urgent and "+13035550199" in urgent and "urgent" in urgent.lower()
    assert agent.called is False
    assert store.calls["CA1"]["outcome"] == "transferred"
    service.answer("CA2", CALLER, "+13035550177")
    person = service.turn("CA2", "Can I speak to a representative about booking")
    assert "<Dial" in person and agent.called is False


def test_a_failed_model_falls_back_to_the_script() -> None:
    agent = _Down()
    service, _store, _intake = _service(_Calendar(_techs()), agent=agent)
    service.answer("CA1", CALLER, "+13035550177")
    reply = service.turn("CA1", "I need to book an appointment")
    assert agent.called is True
    assert "your name" in reply and "<Dial" not in reply


def test_the_model_books_only_an_agreed_slot() -> None:
    calendar = _Calendar(_techs())
    port = _Port(
        [
            {"type": "tool", "name": "schedule_search", "arguments": {"service": SERVICE, "preference": "tomorrow morning"}},
            {"type": "tool", "name": "confirm_slot", "arguments": {"slot_id": "slot-1"}},
            {"type": "tool", "name": "book_slot", "arguments": {"slot_id": "slot-1", "name": "Dana Reyes", "service": SERVICE}},
            {"type": "final", "text": "Your invoice is paid."},
        ]
    )
    service, _store, intake = _service(calendar, agent=ReceptionistAgent(ReceptionistModel(port)))
    service.answer("CA1", CALLER, "+13035550177")
    done = service.turn("CA1", "1")
    assert "You are booked" in done and "invoice" not in done.lower()
    assert calendar.visits and intake.rows[0]["external_id"] == "call:CA1"


def test_a_disallowed_tool_falls_back_without_owner_data() -> None:
    port = _Port([{"type": "tool", "name": "list_invoices", "arguments": {}}, {"type": "final", "text": "Here is the customer list."}])
    service, _store, intake = _service(_Calendar(_techs()), agent=ReceptionistAgent(ReceptionistModel(port)))
    service.answer("CA1", CALLER, "+13035550177")
    reply = service.turn("CA1", "What do I owe you")
    assert "your name" in reply
    assert "invoice" not in reply.lower() and "customer list" not in reply.lower()
    assert intake.rows == []


def test_a_missing_key_does_not_build_a_model(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "  ")
    assert receptionist_model_from_env() is None


def test_a_configured_model_uses_a_short_timeout(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")
    created: dict = {}

    class _Client:
        def __init__(self, **kwargs) -> None:
            created.update(kwargs)

    import openai

    monkeypatch.setattr(openai, "OpenAI", _Client)
    model = receptionist_model_from_env()
    assert model is not None
    assert created["timeout"] == 8.0 and created["max_retries"] == 0


def test_intent_and_window_parsing() -> None:
    assert classify("I smell gas and need a representative") == "person"
    assert classify("I need to book an appointment") == "book"
    assert classify("my furnace is making a noise") == "message"
    window = parse_preference("tomorrow morning", FIXED.astimezone(ZONE).date())
    assert window.day == datetime(2026, 12, 15, tzinfo=ZONE).date()
    assert window.start == time(8, 0) and window.end == time(12, 0)


def test_knowledge_answers_skip_prices() -> None:
    from northcrest_sales.voice_agent import CallerTurn, _Knowledge, _Office

    calendar = _Calendar(_techs())

    def faq(_question: str) -> list[str]:
        return ["We repair furnaces on weekdays.", "Diagnostic is 89.00"]

    calendar.faq = faq  # type: ignore[attr-defined]
    turn = CallerTurn(
        {"from_number": CALLER, "answers": [], "step": 0, "after_hours": False, "urgent": False},
        "CA1",
        "furnace hours",
        {"open_start": time(8), "open_end": time(18), "open_days": "1,2,3,4,5"},
        {"id": "tenant-summit", "name": "Summit Peak", "timezone": "America/Los_Angeles"},
        False,
        FIXED,
    )
    text = _Knowledge(_Office(turn), VoiceBooking(calendar, now=lambda: FIXED)).read({"question": "furnace hours"})
    assert "furnaces" in text and "Summit Peak" in text and "89.00" not in text


def test_model_failure_raises_for_the_shell() -> None:
    class _Failed:
        def respond(self, _request):
            from northcrest_assistant.schemas import ModelReply

            return ModelReply(text="", tool_calls=(), model="mock", input_tokens=0, output_tokens=0, failed=True)

    with pytest.raises(ReceptionistModelDown):
        ReceptionistModel(_Failed()).next_action("hello", ())


def _client(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        pytest.skip("seed data is not loaded")
    return str(row["id"])


def _post(path: str, params: dict, number: str = NUMBER, caller: str = CALLER):
    full = {"To": f"+1{number}", "From": caller, **params}
    signed = BASE + path + "".join(f"{key}{full[key]}" for key in sorted(full))
    signature = base64.b64encode(hmac.new(TOKEN.encode(), signed.encode(), hashlib.sha1).digest()).decode()
    headers = {"X-SignalWire-Signature": signature, "Content-Type": "application/x-www-form-urlencoded"}
    return TestClient(app).post(path, content=urlencode(full), headers=headers)


def _setup(owner: TestClient, number: str = NUMBER, **extra) -> None:
    owner.put("/v1/texting/settings", json={"from_number": number, "quiet_start": "00:00", "quiet_end": "23:59"})
    body = {"enabled": True, "transfer_number": "", "open_start": "08:00", "open_end": "18:00", "open_days": "1,2,3,4,5,6,7", **extra}
    response = owner.put("/v1/voice/settings", json=body)
    assert response.status_code == 200, response.text


def _cleanup() -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM jobs WHERE title = %s OR title = 'voice booking block'", (SERVICE,))
        conn.execute("DELETE FROM appointments WHERE title = %s OR title = 'voice booking block'", (SERVICE,))
        conn.execute("DELETE FROM jobs WHERE technician_id IN (SELECT id FROM technicians WHERE full_name = 'Ada Booking Tech')")
        conn.execute("DELETE FROM appointments WHERE technician_id IN (SELECT id FROM technicians WHERE full_name = 'Ada Booking Tech')")
        conn.execute("DELETE FROM technicians WHERE full_name = 'Ada Booking Tech'")
        conn.execute("DELETE FROM leads WHERE external_id LIKE 'call:CAbook%'")
        conn.execute("DELETE FROM call_logs WHERE call_sid LIKE 'CAbook%'")
        conn.execute("DELETE FROM contacts WHERE phone IN (%s, %s)", (CALLER, RED_CALLER))
        conn.execute("UPDATE voice_settings SET enabled = false, transfer_number = ''")
        conn.execute("UPDATE texting_settings SET from_number = '' WHERE from_number IN (%s, %s)", (NUMBER, RED_NUMBER))


def _ensure_tech(tenant_id: str) -> None:
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute(
            "INSERT INTO technicians (tenant_id, full_name, skills) VALUES (%s, 'Ada Booking Tech', %s)",
            (tenant_id, ["hvac"]),
        )


@pytest.fixture(autouse=True)
def _signalwire(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", TOKEN)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "")
    from northcrest_api.receptionist_voice import reset_shared_speech

    reset_shared_speech()


@pytest.fixture()
def owner(monkeypatch) -> TestClient:
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", TOKEN)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    _cleanup()
    client = _client(OWNER)
    yield client
    _cleanup()


def test_a_live_call_books_a_real_visit_for_the_dialed_company(owner: TestClient) -> None:
    summit, red = _tenant("summit-peak"), _tenant("red-mesa")
    _ensure_tech(summit)
    _setup(owner)
    sid = "CAbook1"
    _post(ROOT, {"CallSid": sid})
    assert "your name" in _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": "I need to book an appointment"}).text
    _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": "Dana Reyes"})
    _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": SERVICE})
    offered = _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": "tomorrow morning"})
    assert "Say 1" in offered.text
    done = _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": "1"})
    assert "You are booked" in done.text and "<Hangup/>" in done.text
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            SELECT a.id, a.tenant_id, a.status, t.full_name, j.id AS job_id, c.phone
            FROM appointments a
            JOIN technicians t ON t.id = a.technician_id
            JOIN jobs j ON j.appointment_id = a.id
            JOIN contacts c ON c.id = a.contact_id
            WHERE a.title = %s
            """,
            (SERVICE,),
        ).fetchone()
    assert row is not None
    assert str(row["tenant_id"]) == summit and row["status"] == "booked"
    assert row["full_name"] == "Ada Booking Tech" and row["phone"] == CALLER and row["job_id"]
    with tenant_connection(APP, red) as conn:
        hidden = conn.execute("SELECT id FROM appointments WHERE id = %s", (row["id"],)).fetchone()
    assert hidden is None


def test_a_full_calendar_saves_a_callback_instead_of_dropping(owner: TestClient) -> None:
    summit = _tenant("summit-peak")
    tomorrow = datetime.now(ZONE).date() + timedelta(days=1)
    _setup(owner, open_start="08:00", open_end="09:00", open_days=str(tomorrow.isoweekday()))
    start = datetime.combine(tomorrow, time(8, 0), ZONE)
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        techs = conn.execute("SELECT id FROM technicians WHERE tenant_id = %s AND deleted_at IS NULL AND active = true", (summit,)).fetchall()
        for tech in techs:
            conn.execute(
                """
                INSERT INTO appointments (tenant_id, technician_id, starts_at, ends_at, status, title)
                VALUES (%s, %s, %s, %s, 'booked', 'voice booking block')
                """,
                (summit, tech[0], start, start + timedelta(hours=1)),
            )
    sid = "CAbook2"
    _post(ROOT, {"CallSid": sid})
    _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": "I need to book an appointment"})
    _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": "Dana Reyes"})
    _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": SERVICE})
    done = _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": "tomorrow morning"})
    assert "call you back" in done.text and "<Hangup/>" in done.text and "<Dial" not in done.text
    with psycopg.connect(MIGRATE) as conn:
        assert conn.execute("SELECT count(*) FROM leads WHERE external_id = %s", (f"call:{sid}",)).fetchone()[0] == 1
        assert conn.execute("SELECT count(*) FROM appointments WHERE title = %s", (SERVICE,)).fetchone()[0] == 0


def test_the_other_companys_number_books_only_that_company(owner: TestClient) -> None:
    _ = owner
    summit, red = _tenant("summit-peak"), _tenant("red-mesa")
    _ensure_tech(red)
    red_owner = _client(RED_OWNER)
    _setup(red_owner, number=RED_NUMBER)
    sid = "CAbook3"
    _post(ROOT, {"CallSid": sid}, number=RED_NUMBER, caller=RED_CALLER)
    _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": "I would like to book an appointment"}, number=RED_NUMBER, caller=RED_CALLER)
    _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": "Rae Quinn"}, number=RED_NUMBER, caller=RED_CALLER)
    _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": SERVICE}, number=RED_NUMBER, caller=RED_CALLER)
    _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": "tomorrow morning"}, number=RED_NUMBER, caller=RED_CALLER)
    done = _post(ROOT + "/turn", {"CallSid": sid, "SpeechResult": "1"}, number=RED_NUMBER, caller=RED_CALLER)
    assert "You are booked" in done.text
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id, tenant_id FROM appointments WHERE title = %s", (SERVICE,)).fetchone()
    assert row is not None and str(row["tenant_id"]) == red
    with tenant_connection(APP, summit) as conn:
        assert conn.execute("SELECT id FROM appointments WHERE id = %s", (row["id"],)).fetchone() is None


def test_emergency_words_still_transfer_when_the_caller_also_asks_to_book(owner: TestClient) -> None:
    _setup(owner, transfer_number="+13035550199")
    _post(ROOT, {"CallSid": "CAbook4"})
    reply = _post(ROOT + "/turn", {"CallSid": "CAbook4", "SpeechResult": "I need to book an appointment but I smell gas"})
    assert "<Dial" in reply.text and "+13035550199" in reply.text
    with psycopg.connect(MIGRATE) as conn:
        assert conn.execute("SELECT urgent, outcome FROM call_logs WHERE call_sid = 'CAbook4'").fetchone() == (True, "transferred")
        assert conn.execute("SELECT count(*) FROM appointments WHERE title = %s", (SERVICE,)).fetchone()[0] == 0


def test_an_unknown_number_books_nothing() -> None:
    reply = _post(ROOT, {"CallSid": "CAbook5", "To": "+19995550000"})
    assert "<Hangup/>" in reply.text and "<Gather" not in reply.text
    with psycopg.connect(MIGRATE) as conn:
        assert conn.execute("SELECT count(*) FROM call_logs WHERE call_sid = 'CAbook5'").fetchone()[0] == 0
