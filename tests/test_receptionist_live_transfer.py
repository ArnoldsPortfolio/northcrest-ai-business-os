"""SignalWire live transfer behind ports. Simulated webhooks only. No real calls."""

import base64
import hashlib
import hmac
import os
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_adapters.signalwire_transfer import SignalWireLiveTransfer, build_live_transfer
from northcrest_ports.voice_cascade import LlmEvent
from northcrest_sales.receptionist.fake_llm import FakeReceptionistLlm
from northcrest_sales.receptionist.hours import HoursGate
from northcrest_sales.receptionist.live_transfer import (
    RING_TIMEOUT_SECONDS,
    LiveTransfer,
    LiveTransferSettings,
    SimulatedLiveTransfer,
)
from northcrest_sales.receptionist.session import SAFETY_LINE, CallSession
from northcrest_sales.receptionist.summary import TransferSummary
from northcrest_sales.receptionist.transfer import CALLBACK_LINE, EMERGENCY_FOLLOW_UP_LINE, FOLLOW_UP_LINE, HOLD_LINE
from northcrest_sales.receptionist.transfer_store import MemoryTransferStore
from northcrest_sales.receptionist.turn import ReceptionistTurn
from northcrest_sales.receptionist.verifier import DecisionKind

from staff_login import StaffLogin

TENANT = "tenant-desert-peak"
OTHER = "tenant-red-mesa"
CALL = "CAcore1"
NUMBER = "+15555550199"
BASE = "https://desk.example.test"
TOKEN = "test-signalwire-key"
VOICE_NUMBER = "3035550177"
CALLER = "+13035550123"

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"


def _settings(**extra) -> LiveTransferSettings:
    values = dict(
        tenant_id=TENANT,
        call_sid=CALL,
        transfer_number=NUMBER,
        office_open=True,
        enabled=True,
    )
    values.update(extra)
    return LiveTransferSettings(**values)


def _live(**extra) -> LiveTransfer:
    store = extra.pop("store", MemoryTransferStore())
    messages = extra.pop("messages", None)
    live = LiveTransfer(_settings(**extra), store=store, messages=messages)
    if messages is None:
        live.messages = SimulatedLiveTransfer(live)
        live.messages.live = live
    return live


def test_summary_names_unknown_fields_and_does_not_guess() -> None:
    session = CallSession(TENANT)
    session.slots.apply({"caller_name": "Lena Ortiz"})
    summary = session.human_summary("caller asked for a person")
    assert "Name: Lena Ortiz" in summary
    assert "Callback: unknown" in summary
    assert "Address: unknown" in summary
    assert "Problem: unknown" in summary
    built = TransferSummary().build(session.slots, "")
    assert "Reason: unknown" in built


def test_model_summary_is_ignored_in_favor_of_code_slots() -> None:
    live = _live()
    port = SimulatedLiveTransfer(live, outcome="accepted")
    session = CallSession(TENANT, transfer_port=port)
    session.slots.apply({"caller_name": "Lena Ortiz", "callback_phone": "7025550101"})
    session.hear("hello")
    session.run_tool("transfer_to_human", {"reason": "asked", "summary": "Invented price $400 and a guessed address"})
    row = live.store.get(TENANT, CALL)
    assert row is not None
    assert "Invented" not in row.summary
    assert "Lena Ortiz" in row.summary
    assert "$400" not in row.summary


def test_dial_twiml_uses_tenant_number_and_twenty_second_timeout() -> None:
    live = _live()
    live.transfer_to_human("asked", "Name: Lena Ortiz")
    xml = live.dial_twiml()
    assert NUMBER in xml
    assert f'timeout="{RING_TIMEOUT_SECONDS}"' in xml
    assert "core-transfer/whisper" in xml
    whisper = live.whisper_twiml()
    assert "Press 1" in whisper
    assert "Lena Ortiz" in whisper


def test_press_1_accepts_and_voicemail_does_not() -> None:
    accepted = _live()
    accepted.transfer_to_human("asked", "Name: unknown")
    yes = accepted.accept("1")
    assert yes["answered"] is True
    assert yes["status"] == "accepted"

    voicemail = _live(call_sid="CAcore2")
    voicemail.transfer_to_human("asked", "Name: unknown")
    missed = voicemail.accept("")
    assert missed["answered"] is False
    assert missed["status"] == "voicemail"
    assert missed["saved"] is True


@pytest.mark.parametrize("outcome", ["no-answer", "busy", "failed", "declined", "voicemail", "caller_hangup"])
def test_failed_paths_return_and_save_a_message(outcome: str) -> None:
    live = _live(call_sid=f"CA{outcome}")
    port = SimulatedLiveTransfer(live, outcome=outcome)
    result = port.transfer_to_human("asked", "Name: Lena Ortiz. Callback: 7025550101")
    assert result["answered"] is False
    assert result["saved"] is True
    row = live.store.get(TENANT, f"CA{outcome}")
    assert row is not None
    assert row.status == "failed"


def test_missing_number_does_not_dial_and_saves_a_message() -> None:
    live = _live(transfer_number="")
    result = live.transfer_to_human("asked", "Name: unknown")
    assert result["answered"] is False
    assert result["status"] == "missing_number"
    assert result["saved"] is True
    assert live.dial_twiml().endswith("<Hangup/></Response>")


def test_unanswered_emergency_live_transfer_uses_the_safe_follow_up() -> None:
    from northcrest_api.core_transfer_routes import unanswered_line

    live = _live(call_sid="CAemerg")
    port = SimulatedLiveTransfer(live, outcome="no-answer", saved=False)
    session = CallSession(TENANT, transfer_port=port)
    decision = session.hear("I smell gas near the furnace")
    assert decision.speak == f"{SAFETY_LINE} {EMERGENCY_FOLLOW_UP_LINE}"
    assert FOLLOW_UP_LINE not in decision.speak
    assert CALLBACK_LINE not in decision.speak
    assert HOLD_LINE not in decision.speak
    row = live.store.get(TENANT, "CAemerg")
    assert row is not None
    assert row.reason == "emergency"
    assert unanswered_line({"saved": False, "reason": "emergency"}) == EMERGENCY_FOLLOW_UP_LINE
    assert unanswered_line({"saved": True, "reason": "emergency"}) == CALLBACK_LINE
    assert unanswered_line({"saved": False, "reason": "asked"}) == FOLLOW_UP_LINE


def test_after_hours_non_urgent_takes_a_message_emergency_still_dials() -> None:
    closed = _live(office_open=False)
    taken = closed.transfer_to_human("caller asked for a person", "Name: unknown")
    assert taken["status"] == "after_hours"
    assert taken["answered"] is False
    urgent = _live(office_open=False, call_sid="CAurgent")
    ringing = urgent.transfer_to_human("emergency", "Name: unknown")
    assert ringing["status"] == "ringing"


def test_hours_gate_matches_gather_rule() -> None:
    gate = HoursGate()
    now = datetime(2026, 12, 22, 20, 0, tzinfo=timezone.utc)
    settings = {"open_days": "1,2,3,4,5", "open_start": datetime.strptime("08:00", "%H:%M").time(), "open_end": datetime.strptime("18:00", "%H:%M").time()}
    closed = gate.decide(now=now, zone="UTC", settings=settings, urgent=False, transfer_number=NUMBER)
    assert closed.may_dial is False
    urgent = gate.decide(now=now, zone="UTC", settings=settings, urgent=True, transfer_number=NUMBER)
    assert urgent.may_dial is True


def test_duplicate_and_late_webhooks_do_not_change_a_terminal_row() -> None:
    live = _live()
    live.transfer_to_human("asked", "Name: unknown")
    live.accept("1")
    late = live.accept("1")
    assert late["operator_message"].startswith("A duplicate")
    failed = live.dial_result("no-answer")
    assert failed["status"] == "accepted"
    again = live.transfer_to_human("asked", "Name: unknown")
    assert again["status"] == "accepted"


def test_wrong_tenant_cannot_read_or_accept_another_company_call() -> None:
    store = MemoryTransferStore()
    first = LiveTransfer(_settings(), store=store, messages=SimulatedLiveTransfer.__new__(SimulatedLiveTransfer))
    first.messages = SimulatedLiveTransfer(first)
    first.transfer_to_human("asked", "Name: unknown")
    other = LiveTransfer(_settings(tenant_id=OTHER), store=store, messages=SimulatedLiveTransfer.__new__(SimulatedLiveTransfer))
    other.messages = SimulatedLiveTransfer(other)
    assert other.store.get(OTHER, CALL) is None
    stolen = other.accept("1")
    assert stolen["status"] == "wrong_tenant"
    assert store.get(TENANT, CALL) is not None
    assert store.get(TENANT, CALL).status == "ringing"


def test_disabled_flag_does_not_dial() -> None:
    live = LiveTransfer(_settings(enabled=False), store=MemoryTransferStore())
    result = live.transfer_to_human("asked", "Name: unknown")
    assert result["status"] == "disabled"
    assert build_live_transfer(_settings(enabled=True)) is None


def test_call_control_refuses_a_number_that_is_not_the_tenant_setting() -> None:
    live = _live()
    adapter = SignalWireLiveTransfer(live)
    adapter.transfer(CALL, "+15555550188")
    assert live.store.get(TENANT, CALL) is None
    adapter.transfer(CALL, NUMBER)
    row = live.store.get(TENANT, CALL)
    assert row is not None
    assert row.status == "ringing"


def _client(email: str) -> TestClient:
    from northcrest_api.main import app

    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


def _sign(path: str, params: dict) -> dict:
    full = {"To": f"+1{VOICE_NUMBER}", "From": CALLER, **params}
    data = BASE + path + "".join(f"{key}{full[key]}" for key in sorted(full))
    signature = base64.b64encode(hmac.new(TOKEN.encode(), data.encode(), hashlib.sha1).digest()).decode()
    return {"content": urlencode(full), "headers": {"X-SignalWire-Signature": signature, "Content-Type": "application/x-www-form-urlencoded"}}


@pytest.fixture()
def owner(monkeypatch) -> TestClient:
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", TOKEN)
    monkeypatch.setenv("RECEPTIONIST_LIVE_TRANSFER", "")
    return _client(OWNER)


def test_core_transfer_webhooks_need_a_valid_signature(owner: TestClient) -> None:
    from northcrest_api.main import app

    anon = TestClient(app)
    path = "/v1/webhooks/signalwire/voice/core-transfer/whisper"
    bad = anon.post(path, content="CallSid=CAcore1", headers={"X-SignalWire-Signature": "nope", "Content-Type": "application/x-www-form-urlencoded"})
    assert bad.status_code == 403


def test_core_transfer_webhooks_stay_off_by_default(owner: TestClient) -> None:
    from northcrest_api.main import app

    path = "/v1/webhooks/signalwire/voice/core-transfer/whisper"
    reply = TestClient(app).post(path, **_sign(path, {"CallSid": CALL}))
    assert reply.status_code == 200
    assert "<Hangup/>" in reply.text


def test_live_gather_dial_path_is_unchanged(owner: TestClient) -> None:
    """With the live-transfer flag off, Gather calls still use the existing script."""
    owner.put("/v1/texting/settings", json={"from_number": VOICE_NUMBER, "quiet_start": "00:00", "quiet_end": "23:59"})
    saved = owner.put(
        "/v1/voice/settings",
        json={"enabled": True, "transfer_number": NUMBER, "open_start": "00:00", "open_end": "23:59", "open_days": "1,2,3,4,5,6,7"},
    )
    assert saved.status_code == 200, saved.text
    from northcrest_api.main import app

    root = "/v1/webhooks/signalwire/voice"
    answered = TestClient(app).post(root, **_sign(root, {"CallSid": "CAtestlive"}))
    assert answered.status_code == 200
    assert "<Gather" in answered.text
    assert "core-transfer" not in answered.text
    reply = TestClient(app).post(root + "/turn", **_sign(root + "/turn", {"CallSid": "CAtestlive", "SpeechResult": "can I talk to a real person"}))
    assert "<Dial" in reply.text and NUMBER in reply.text
    assert "core-transfer" not in reply.text
    emergency = TestClient(app).post(root, **_sign(root, {"CallSid": "CAtestgas"}))
    assert emergency.status_code == 200
    gas = TestClient(app).post(root + "/turn", **_sign(root + "/turn", {"CallSid": "CAtestgas", "SpeechResult": "I smell gas in my kitchen"}))
    assert "<Dial" in gas.text and NUMBER in gas.text
    assert "core-transfer" not in gas.text
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM call_logs WHERE call_sid IN ('CAtestlive', 'CAtestgas')")
        conn.execute("UPDATE voice_settings SET enabled = false, transfer_number = ''")
        conn.execute("UPDATE texting_settings SET from_number = ''")


MUST_TRANSFER = (
    "how much to replace the compressor",
    "this is a billing question",
    "I have a complaint",
    "I need a refund",
    "is this under warranty",
    "I want to talk to a person",
)

NON_TRANSFER = (
    "The AC is not cooling and I need someone tomorrow.",
    "my furnace is making a noise",
    "what are your hours",
)


def test_must_do_turns_reach_a_simulated_accepted_transfer() -> None:
    hits = 0
    for heard in MUST_TRANSFER:
        live = _live(call_sid=f"CA{hits}")
        port = SimulatedLiveTransfer(live, outcome="accepted")
        session = CallSession(TENANT, transfer_port=port)
        session.hear("hello")
        spoken = ReceptionistTurn(FakeReceptionistLlm(script=[[LlmEvent(kind="text", text="Sure, I can keep helping."), LlmEvent(kind="done")]])).run(
            session, heard
        )
        needed = session.verify_no_tool(heard)
        assert spoken.code_only == "transfer"
        assert spoken.tool_result.get("answered") is True
        assert HOLD_LINE in spoken.text
        if needed.kind is DecisionKind.REQUIRE or spoken.code_only == "transfer":
            hits += 1
    assert hits == len(MUST_TRANSFER)


def test_ordinary_turns_are_not_false_transfers() -> None:
    false_transfers = 0
    for heard in NON_TRANSFER:
        live = _live(call_sid="CAordinary")
        port = SimulatedLiveTransfer(live, outcome="accepted")
        session = CallSession(TENANT, transfer_port=port)
        spoken = ReceptionistTurn(FakeReceptionistLlm()).run(session, heard)
        if spoken.code_only == "transfer" or port.dials:
            false_transfers += 1
    assert false_transfers == 0


def test_code_overhead_per_turn_stays_small() -> None:
    session = CallSession(TENANT)
    session.hear("hello")
    started = time.perf_counter()
    for _ in range(1000):
        session.verify_no_tool("the AC is warm")
        session.human_summary("asked")
    elapsed_ms = (time.perf_counter() - started) * 1000
    per_turn_us = (elapsed_ms / 1000) * 1000
    assert per_turn_us < 2000
    print(f"code overhead per turn: {per_turn_us:.1f} microseconds")


def test_postgres_transfer_status_is_idempotent_and_tenant_isolated() -> None:
    from northcrest_db.session import tenant_connection
    from northcrest_db.transfer_store import TransferStore
    from northcrest_sales.receptionist.transfer_store import TransferRecord

    with psycopg.connect(MIGRATE) as conn:
        tenants = conn.execute("SELECT id FROM tenants ORDER BY name").fetchall()
    if len(tenants) < 2:
        pytest.skip("seed tenants missing")
    first, second = str(tenants[0][0]), str(tenants[1][0])
    sid = "CApgtransfer1"
    with tenant_connection(os.environ["DATABASE_URL"], first) as conn:
        store = TransferStore(conn)
        store.request(TransferRecord(tenant_id=first, call_sid=sid, status="requested", summary="Name: Lena Ortiz"))
        store.request(TransferRecord(tenant_id=first, call_sid=sid, status="requested", summary="changed"))
        store.advance(first, sid, "ringing")
        store.advance(first, sid, "accepted", answered=True)
        late = store.advance(first, sid, "failed")
        assert late is not None
        assert late.status == "accepted"
        assert late.summary == "Name: Lena Ortiz"
    with tenant_connection(os.environ["DATABASE_URL"], second) as conn:
        hidden = TransferStore(conn).get(second, sid)
        assert hidden is None
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM receptionist_call_transfers WHERE call_sid = %s", (sid,))
