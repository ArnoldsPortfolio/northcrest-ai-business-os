"""The live receptionist stream: signed entry, audio bridge, four caller tools, and the scripted fallback."""

import asyncio
import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from xml.sax.saxutils import unescape

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_db.intake_store import IntakeStore
from northcrest_db.session import tenant_connection
from northcrest_db.voice_booking import VoiceBookingStore
from northcrest_db.voice_store import VoiceStore
from northcrest_sales.intake_service import IntakeService
from northcrest_sales.streaming.catalog import TOOL_NAMES, tool_specs
from northcrest_sales.streaming.gate import connect_response, stream_url, streaming_ready
from northcrest_sales.streaming.openai_realtime import OpenAIRealtimeVoiceProvider, event_from_payload, session_update
from northcrest_sales.streaming.port import StreamConfig, VoiceEvent
from northcrest_sales.streaming.slots import filter_hint, free_slots, spoken_time
from northcrest_sales.streaming.token import TTL_SECONDS, StreamSetupError, sign_stream_token, verify_stream_token
from northcrest_sales.streaming.tools import CallerTools
from starlette.websockets import WebSocketDisconnect

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
APP_DSN = os.environ["DATABASE_URL"]
OWNER = "jordan.hale@summitpeak.example"
BASE = "https://desk.example.test"
TOKEN = "test-signalwire-key"
NUMBER = "3035550177"
CALLER = "+13035550991"
ROOT = "/v1/webhooks/signalwire/voice"
STREAM = "/v1/webhooks/signalwire/voice/stream"
NOW = datetime(2026, 12, 21, 17, 0, tzinfo=timezone.utc)


def _client() -> TestClient:
    from staff_login import StaffLogin

    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": OWNER, "password": StaffLogin().password_for(OWNER)})
    assert response.status_code == 200, response.text
    return client


@pytest.fixture()
def owner() -> TestClient:
    return _client()


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", TOKEN)
    monkeypatch.setenv("VOICE_STREAMING_ENABLED", "")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    yield
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM jobs WHERE appointment_id IN (SELECT id FROM appointments WHERE title LIKE 'voice stream%')")
        conn.execute("DELETE FROM appointments WHERE title LIKE 'voice stream%'")
        conn.execute("DELETE FROM leads WHERE external_id LIKE 'call:CAstream%'")
        conn.execute("DELETE FROM call_logs WHERE call_sid LIKE 'CAstream%'")
        conn.execute("DELETE FROM technicians WHERE full_name = 'Stream Only Summit'")
        conn.execute("DELETE FROM contacts WHERE phone = %s", (CALLER,))
        conn.execute("UPDATE voice_settings SET enabled = false, transfer_number = ''")
        conn.execute("UPDATE texting_settings SET from_number = ''")


def _setup(owner: TestClient, **extra) -> None:
    owner.put("/v1/texting/settings", json={"from_number": NUMBER, "quiet_start": "00:00", "quiet_end": "23:59"})
    body = {"enabled": True, "transfer_number": "", "open_start": "08:00", "open_end": "18:00", "open_days": "1,2,3,4,5", **extra}
    response = owner.put("/v1/voice/settings", json=body)
    assert response.status_code == 200, response.text


def _post(path: str, params: dict):
    full = {"To": f"+1{NUMBER}", "From": CALLER, **params}
    data = BASE + path + "".join(f"{key}{full[key]}" for key in sorted(full))
    signature = base64.b64encode(hmac.new(TOKEN.encode(), data.encode(), hashlib.sha1).digest()).decode()
    headers = {"X-SignalWire-Signature": signature, "Content-Type": "application/x-www-form-urlencoded"}
    return TestClient(app).post(path, content=urlencode(full), headers=headers)


def _enable(monkeypatch) -> None:
    monkeypatch.setenv("VOICE_STREAMING_ENABLED", "1")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-used")
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", TOKEN)


def _tenant(slug: str) -> str:
    with psycopg.connect(MIGRATE) as conn:
        return str(conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()[0])


def _token_from(xml: str) -> str:
    marker = 'name="token" value="'
    start = xml.index(marker) + len(marker)
    return unescape(xml[start : xml.index('"', start)])


class ScriptedProvider:
    def __init__(self, script: list[VoiceEvent]) -> None:
        self.script = list(script)
        self.audio: list[str] = []
        self.cancelled = 0
        self.results: list[tuple[str, str]] = []
        self.config: StreamConfig | None = None
        self._queue: asyncio.Queue | None = None

    async def connect(self, config: StreamConfig) -> None:
        self.config = config
        self._queue = asyncio.Queue()
        for event in self.script:
            await self._queue.put(event)

    async def send_audio(self, payload: str) -> None:
        self.audio.append(payload)
        if self._queue is not None:
            await self._queue.put(VoiceEvent.speech_started())

    async def cancel_response(self) -> None:
        self.cancelled += 1

    async def submit_tool_result(self, call_id: str, output: str) -> None:
        self.results.append((call_id, output))

    async def events(self):
        while self._queue is not None:
            event = await self._queue.get()
            if event is None:
                return
            yield event

    async def close(self) -> None:
        if self._queue is not None:
            await self._queue.put(None)


class _Upstream:
    def __init__(self, incoming: list[dict]) -> None:
        self.sent: list[dict] = []
        self.incoming = incoming
        self.closed = False

    async def send(self, text: str) -> None:
        self.sent.append(json.loads(text))

    def __aiter__(self):
        return self._read()

    async def _read(self):
        for item in self.incoming:
            yield json.dumps(item)

    async def close(self) -> None:
        self.closed = True


def test_a_token_binds_the_call_and_expires():
    now = datetime(2026, 12, 21, tzinfo=timezone.utc)
    token = sign_stream_token(TOKEN, "CAstreamtoken1", "tenant-1", "+13035550991", "+13035550177", False, now)
    claims = verify_stream_token(TOKEN, token, now + timedelta(seconds=30))
    assert claims is not None
    assert claims.call_sid == "CAstreamtoken1" and claims.tenant_id == "tenant-1" and claims.after_hours is False
    assert verify_stream_token(TOKEN, token, now + timedelta(seconds=TTL_SECONDS + 5)) is None
    flipped = token[:-1] + ("A" if token[-1] != "A" else "B")
    assert verify_stream_token(TOKEN, flipped, now) is None
    assert verify_stream_token("other-secret", token, now) is None
    assert verify_stream_token(TOKEN, "", now) is None


def test_streaming_turns_on_only_when_every_piece_is_set(monkeypatch):
    assert streaming_ready() is False
    monkeypatch.setenv("VOICE_STREAMING_ENABLED", "1")
    assert streaming_ready() is False
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", TOKEN)
    assert streaming_ready() is True
    assert stream_url() == f"wss://desk.example.test{STREAM}"
    monkeypatch.setenv("PUBLIC_BASE_URL", "notaurl")
    assert connect_response("CAstreamtoken1", "tenant-1", CALLER, "+13035550177", False) == ""


def test_answer_uses_the_stream_when_it_is_on_and_the_script_when_it_is_not(owner: TestClient, monkeypatch) -> None:
    _setup(owner)
    script = _post(ROOT, {"CallSid": "CAstreamanswer1"})
    assert "<Gather" in script.text and "<Connect>" not in script.text
    _enable(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "")
    assert "<Gather" in _post(ROOT, {"CallSid": "CAstreamanswer2"}).text
    _enable(monkeypatch)
    monkeypatch.setenv("PUBLIC_BASE_URL", "notaurl")
    assert "<Connect>" not in _post(ROOT, {"CallSid": "CAstreamanswer3"}).text
    _enable(monkeypatch)
    live = _post(ROOT, {"CallSid": "CAstreamanswer4"})
    assert "<Connect>" in live.text and "<Gather" not in live.text
    assert f'url="wss://desk.example.test{STREAM}"' in live.text
    claims = verify_stream_token(TOKEN, _token_from(live.text))
    assert claims is not None and claims.call_sid == "CAstreamanswer4" and claims.from_number == CALLER
    with psycopg.connect(MIGRATE) as conn:
        row = conn.execute("SELECT outcome, after_hours FROM call_logs WHERE call_sid = 'CAstreamanswer4'").fetchone()
    assert row == ("started", False)


def test_a_bad_stream_token_closes_without_opening_a_provider(owner: TestClient, monkeypatch) -> None:
    _setup(owner)
    _enable(monkeypatch)
    opened: list[str] = []

    def factory():
        opened.append("opened")
        return ScriptedProvider([])

    monkeypatch.setattr("northcrest_api.voice_routes.build_stream_provider", factory)
    with TestClient(app).websocket_connect(STREAM) as socket:
        socket.send_json({"event": "connected"})
        socket.send_json({"event": "start", "start": {"streamSid": "MZ1", "callSid": "CAstreamreject1", "customParameters": {"token": "nope"}}})
        with pytest.raises(WebSocketDisconnect) as caught:
            socket.receive_json()
    assert caught.value.code == 1008 and opened == []
    expired = sign_stream_token(TOKEN, "CAstreamreject1", _tenant("summit-peak"), CALLER, f"+1{NUMBER}", False, NOW - timedelta(hours=1))
    with TestClient(app).websocket_connect(STREAM) as socket:
        socket.send_json({"event": "start", "start": {"streamSid": "MZ1", "callSid": "CAstreamreject1", "customParameters": {"token": expired}}})
        with pytest.raises(WebSocketDisconnect) as caught:
            socket.receive_json()
    assert caught.value.code == 1008
    stolen = sign_stream_token(TOKEN, "CAstreamreject1", _tenant("summit-peak"), CALLER, f"+1{NUMBER}", False)
    with TestClient(app).websocket_connect(STREAM) as socket:
        socket.send_json({"event": "start", "start": {"streamSid": "MZ1", "callSid": "CAstreamother1", "customParameters": {"token": stolen}}})
        with pytest.raises(WebSocketDisconnect) as caught:
            socket.receive_json()
    assert caught.value.code == 1008 and opened == []


def test_audio_barge_in_and_a_lead_cross_the_socket(owner: TestClient, monkeypatch) -> None:
    _setup(owner)
    _enable(monkeypatch)
    live = _post(ROOT, {"CallSid": "CAstreamlive01"})
    token = _token_from(live.text)
    provider = ScriptedProvider(
        [
            VoiceEvent.tool("capture_lead", {"name": "Dana Reyes", "problem": "voice stream furnace"}, "tool-1"),
            VoiceEvent.tool("list_invoices", {}, "tool-2"),
            VoiceEvent.audio_out("AQID"),
        ]
    )
    monkeypatch.setattr("northcrest_api.voice_routes.build_stream_provider", lambda: provider)
    with TestClient(app).websocket_connect(STREAM) as socket:
        socket.send_json({"event": "connected", "protocol": "Call", "version": "1.0.0"})
        socket.send_json(
            {
                "event": "start",
                "streamSid": "MZlive",
                "start": {"streamSid": "MZlive", "callSid": "CAstreamlive01", "customParameters": {"token": token}},
            }
        )
        audio = socket.receive_json()
        socket.send_json({"event": "media", "streamSid": "MZlive", "media": {"track": "inbound", "payload": "////"}})
        clear = socket.receive_json()
        socket.send_json({"event": "stop", "streamSid": "MZlive", "stop": {"callSid": "CAstreamlive01"}})
        with pytest.raises(WebSocketDisconnect):
            socket.receive_json()
    assert audio == {"event": "media", "streamSid": "MZlive", "media": {"payload": "AQID"}}
    assert clear == {"event": "clear", "streamSid": "MZlive"}
    assert provider.cancelled == 1 and provider.audio == ["////"]
    saved = json.loads(provider.results[0][1])
    refused = json.loads(provider.results[1][1])
    assert saved["ok"] is True and "Dana" not in saved["say"]
    assert refused["ok"] is False and "not available" in refused["say"]
    assert provider.config is not None and "automated" in provider.config.instructions and "check_slots" in provider.config.instructions
    with psycopg.connect(MIGRATE) as conn:
        row = conn.execute("SELECT outcome, duration_seconds, from_number FROM call_logs WHERE call_sid = 'CAstreamlive01'").fetchone()
        lead = conn.execute("SELECT problem FROM leads WHERE external_id = 'call:CAstreamlive01'").fetchone()
    assert row[0] == "lead_saved" and row[1] is not None and row[1] >= 0 and row[2] == CALLER
    assert lead[0] == "voice stream furnace"


def test_a_failed_upstream_sends_the_call_back_to_the_script(owner: TestClient, monkeypatch) -> None:
    _setup(owner)
    _enable(monkeypatch)
    token = _token_from(_post(ROOT, {"CallSid": "CAstreamfail01"}).text)

    class Down:
        async def connect(self, config) -> None:
            raise RuntimeError("upstream down")

        async def close(self) -> None:
            return None

    class Redirects:
        def __init__(self) -> None:
            self.twiml = ""

        def redirect(self, call_sid: str, twiml: str) -> None:
            self.twiml = twiml

    redirects = Redirects()
    monkeypatch.setattr("northcrest_api.voice_routes.build_stream_provider", lambda: Down())
    monkeypatch.setattr("northcrest_api.voice_stream_wiring.SignalWireCallControl.from_env", lambda: redirects)
    with TestClient(app).websocket_connect(STREAM) as socket:
        socket.send_json({"event": "start", "start": {"streamSid": "MZ", "callSid": "CAstreamfail01", "customParameters": {"token": token}}})
        with pytest.raises(WebSocketDisconnect) as caught:
            socket.receive_json()
    assert caught.value.code == 1011
    assert "<Gather" in redirects.twiml and "/voice/turn" in redirects.twiml
    with psycopg.connect(MIGRATE) as conn:
        assert conn.execute("SELECT outcome FROM call_logs WHERE call_sid = 'CAstreamfail01'").fetchone()[0] == "abandoned"


def test_the_four_tools_stay_inside_one_company(owner: TestClient) -> None:
    _setup(owner, transfer_number="+13035550199")
    summit, red = _tenant("summit-peak"), _tenant("red-mesa")
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tech = str(
            conn.execute(
                "INSERT INTO technicians (tenant_id, full_name, skills, active) VALUES (%s, 'Stream Only Summit', '{}', true) RETURNING id",
                (summit,),
            ).fetchone()[0]
        )
    notes: list[str] = []
    with tenant_connection(APP_DSN, summit) as conn:
        tools = _tools(conn, summit, "CAstreambook01", False, notes)
        offered = json.loads(tools.check_slots({"day_hint": "Monday morning"}))
        assert offered["slots"] and all("slot_id" in slot and "spoken" in slot for slot in offered["slots"])
        booked = json.loads(tools.book_appointment({"slot_id": offered["slots"][0]["slot_id"], "name": "Dana Reyes", "problem": "voice stream furnace"}))
        assert booked["ok"] is True and "Booked" in booked["say"] and booked["lead_id"]
        again = json.loads(tools.capture_lead({"name": "Dana Reyes", "problem": "voice stream furnace"}))
        assert again["ok"] is True and again["lead_id"] == booked["lead_id"]
        forged = json.loads(tools.book_appointment({"slot_id": f"{tech}~2030-01-01T17:00:00Z", "name": "Dana Reyes", "problem": "voice stream furnace"}))
        assert forged["ok"] is False
        dialed: list[tuple[str, str]] = []
        tools._transfer = _Dial(dialed)
        quiet = json.loads(tools.transfer_call({"emergency": False, "summary": "a person please"}))
        assert quiet["ok"] is True and dialed == [("CAstreambook01", "+13035550199")]
    with tenant_connection(APP_DSN, red) as conn:
        foreign = _tools(conn, red, "CAstreamred001", True, notes)
        assert foreign._booking.technician_open(tech) is False
        hidden = foreign.check_slots({})
        assert "Stream Only Summit" not in hidden and tech not in hidden
        blocked = json.loads(foreign.book_appointment({"slot_id": f"{tech}~2030-01-01T17:00:00Z", "name": "Pat", "problem": "voice stream furnace"}))
        assert blocked["ok"] is False
        foreign._voice.settings()
        _set_transfer(conn, "+13035550188")
        after_hours = json.loads(foreign.transfer_call({"emergency": False, "summary": "representative"}))
        assert after_hours["ok"] is False and "closed" in after_hours["say"]
        emergency_notes: list[str] = []
        dialed_red: list[tuple[str, str]] = []
        foreign._notify = lambda title, body, href: emergency_notes.append(title)
        foreign._transfer = _Dial(dialed_red)
        urgent = json.loads(foreign.transfer_call({"emergency": True, "summary": "I smell gas"}))
        assert urgent["ok"] is True and emergency_notes == ["Urgent call"]
        assert dialed_red == [("CAstreamred001", "+13035550188")]
    with psycopg.connect(MIGRATE) as conn:
        visit = conn.execute(
            "SELECT tenant_id::text, status FROM appointments WHERE title = 'voice stream furnace' ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    assert visit == (summit, "booked")


def test_realtime_session_is_g711_ulaw_with_only_the_caller_tools():
    payload = session_update(StreamConfig("Say you are automated."), "shimmer")
    session = payload["session"]
    assert session["audio"]["input"]["format"] == {"type": "audio/pcmu"}
    assert session["audio"]["output"] == {"format": {"type": "audio/pcmu"}, "voice": "shimmer"}
    assert session["audio"]["input"]["turn_detection"]["type"] == "server_vad"
    names = [tool["name"] for tool in session["tools"]]
    assert names == list(TOOL_NAMES)
    assert all(tool["type"] == "function" for tool in session["tools"])
    assert "mcp" not in json.dumps(payload)
    assert [tool["name"] for tool in tool_specs()] == list(TOOL_NAMES)
    assert event_from_payload({"type": "input_audio_buffer.speech_started"}) == VoiceEvent.speech_started()
    assert event_from_payload({"type": "response.output_audio.delta", "delta": "AQID"}).audio == "AQID"
    assert event_from_payload({"type": "response.audio.delta", "delta": "QQ=="}).audio == "QQ=="
    tool = event_from_payload({"type": "response.function_call_arguments.done", "name": "check_slots", "call_id": "c1", "arguments": "{}"})
    assert tool is not None and tool.name == "check_slots" and tool.arguments == {}


def test_the_provider_sends_ulaw_audio_and_cancels_on_request():
    upstream = _Upstream([{"type": "input_audio_buffer.speech_started"}, {"type": "response.output_audio.delta", "delta": "AQID"}])

    async def opener(url: str, headers: dict):
        assert url.endswith("model=gpt-realtime-2.1")
        assert headers["Authorization"] == "Bearer sk-test"
        return upstream

    async def run() -> list[VoiceEvent]:
        provider = OpenAIRealtimeVoiceProvider(api_key="sk-test", connect=opener, voice="nope")
        await provider.connect(StreamConfig("Hello"))
        found = [event async for event in provider.events()]
        await provider.send_audio("////")
        await provider.cancel_response()
        await provider.submit_tool_result("c1", "{}")
        await provider.close()
        return found

    events = asyncio.run(run())
    kinds = [event.kind for event in events]
    assert kinds == ["speech_started", "audio"]
    assert upstream.sent[0]["type"] == "session.update"
    assert upstream.sent[0]["session"]["audio"]["output"]["voice"] == "shimmer"
    assert upstream.sent[1] == {"type": "response.create"}
    assert upstream.sent[2] == {"type": "input_audio_buffer.append", "audio": "////"}
    assert upstream.sent[3] == {"type": "response.cancel"}
    assert upstream.sent[4]["item"]["type"] == "function_call_output"
    assert upstream.closed is True

    async def missing_key() -> None:
        await OpenAIRealtimeVoiceProvider(api_key="  ", connect=opener).connect(StreamConfig("Hello"))

    with pytest.raises(StreamSetupError):
        asyncio.run(missing_key())


def test_slot_hints_and_overlaps_are_pure():
    start = datetime(2026, 12, 21, 18, 0, tzinfo=timezone.utc)
    end = start + timedelta(hours=1)
    later = start + timedelta(hours=5)
    windows = [(start, end), (later, later + timedelta(hours=1))]
    techs = [{"id": "tech-1", "full_name": "Riley"}]
    busy = [{"technician_id": "tech-1", "starts_at": start, "ends_at": end}]
    free = free_slots(windows, techs, busy)
    assert len(free) == 1 and free[0]["starts_at"] == later
    slots = [
        {"starts_at": start, "spoken": spoken_time(start, "America/Los_Angeles")},
        {"starts_at": later, "spoken": spoken_time(later, "America/Los_Angeles")},
    ]
    morning = filter_hint(slots, "Monday morning", "America/Los_Angeles")
    assert len(morning) == 1 and morning[0]["starts_at"] == start
    assert "10:00 AM" in spoken_time(start, "America/Los_Angeles")


def test_streaming_code_does_not_reach_the_personal_assistant():
    root = os.path.join("packages", "sales", "northcrest_sales", "streaming")
    names = [name for name in os.listdir(root) if name.endswith(".py")]
    text = "\n".join(open(os.path.join(root, name), encoding="utf-8").read() for name in names)
    assert "northcrest_assistant" not in text
    assert "Andrea" not in text


def _tools(conn, tenant: str, sid: str, after_hours: bool, notes: list[str]) -> CallerTools:
    voice = VoiceStore(conn)
    voice.open_call(sid, CALLER, f"+1{NUMBER}", after_hours)
    store = IntakeStore(conn)

    def notify(title: str, body: str, href: str) -> None:
        notes.append(title)

    claims = verify_stream_token(TOKEN, sign_stream_token(TOKEN, sid, tenant, CALLER, f"+1{NUMBER}", after_hours))
    assert claims is not None
    return CallerTools(voice, VoiceBookingStore(conn), IntakeService(store, notify), claims, notify, None, store, lambda: NOW)


def _set_transfer(conn, number: str) -> None:
    conn.execute("UPDATE voice_settings SET transfer_number = %s WHERE tenant_id = app_tenant()", (number,))


class _Dial:
    def __init__(self, calls: list[tuple[str, str]]) -> None:
        self.calls = calls

    def transfer(self, call_sid: str, number: str) -> None:
        self.calls.append((call_sid, number))
