import base64
import hashlib
import hmac
import os
from datetime import datetime, time, timezone
from urllib.parse import urlencode

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api.main import app  # noqa: E402
from northcrest_api.receptionist_voice import PHONE_TTS_TIMEOUT_SECONDS, reset_shared_speech  # noqa: E402
from northcrest_assistant.voices import HAILEY_VOICE_ID  # noqa: E402
from northcrest_sales.voice import is_open, is_urgent  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
BASE = "https://desk.example.test"
TOKEN = "test-signalwire-key"
NUMBER = "3035550177"
CALLER = "+13035550123"
ROOT = "/v1/webhooks/signalwire/voice"
EVERY_DAY = "1,2,3,4,5,6,7"


def _client(email: str) -> TestClient:
    client = TestClient(app)
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


@pytest.fixture()
def owner() -> TestClient:
    return _client(OWNER)


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", TOKEN)
    monkeypatch.setenv("ELEVENLABS_API_KEY", "")
    reset_shared_speech()
    yield
    reset_shared_speech()
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("DELETE FROM leads WHERE external_id LIKE 'call:CAtest%' OR problem LIKE '%voice test%'")
        conn.execute("DELETE FROM call_logs WHERE call_sid LIKE 'CAtest%'")
        conn.execute("UPDATE voice_settings SET enabled = false, transfer_number = ''")
        conn.execute("UPDATE texting_settings SET from_number = ''")


def _setup(owner: TestClient, **extra) -> None:
    owner.put("/v1/texting/settings", json={"from_number": NUMBER, "quiet_start": "00:00", "quiet_end": "23:59"})
    body = {"enabled": True, "transfer_number": "", "open_start": "00:00", "open_end": "23:59", "open_days": EVERY_DAY, **extra}
    response = owner.put("/v1/voice/settings", json=body)
    assert response.status_code == 200, response.text


def _post(path: str, params: dict):
    full = {"To": f"+1{NUMBER}", "From": CALLER, **params}
    data = BASE + path + "".join(f"{key}{full[key]}" for key in sorted(full))
    signature = base64.b64encode(hmac.new(TOKEN.encode(), data.encode(), hashlib.sha1).digest()).decode()
    headers = {"X-SignalWire-Signature": signature, "Content-Type": "application/x-www-form-urlencoded"}
    return TestClient(app).post(path, content=urlencode(full), headers=headers)


def _lead_count(owner: TestClient) -> int:
    with psycopg.connect(MIGRATE) as conn:
        return conn.execute("SELECT count(*) FROM leads WHERE external_id = 'call:CAtest1'").fetchone()[0]


def test_a_full_call_saves_the_caller_as_a_lead(owner: TestClient) -> None:
    _setup(owner)
    first = _post(ROOT, {"CallSid": "CAtest1"})
    assert first.status_code == 200 and "automated receptionist" in first.text and "<Gather" in first.text
    second = _post(ROOT + "/turn", {"CallSid": "CAtest1", "SpeechResult": "my furnace is making a voice test noise"})
    assert "your name" in second.text
    third = _post(ROOT + "/turn", {"CallSid": "CAtest1", "SpeechResult": "Dana Reyes"})
    assert "<Hangup/>" in third.text and "call you back" in third.text
    assert _lead_count(owner) == 1
    calls = owner.get("/v1/voice/status").json()["calls"]
    mine = next(c for c in calls if c["from_number"] == CALLER)
    assert mine["outcome"] == "lead_saved" and mine["lead_id"]


def test_a_repeat_delivery_does_not_make_a_second_lead(owner: TestClient) -> None:
    _setup(owner)
    _post(ROOT, {"CallSid": "CAtest1"})
    _post(ROOT + "/turn", {"CallSid": "CAtest1", "SpeechResult": "voice test leak"})
    _post(ROOT + "/turn", {"CallSid": "CAtest1", "SpeechResult": "Sam"})
    _post(ROOT + "/turn", {"CallSid": "CAtest1", "SpeechResult": "Sam"})
    assert _lead_count(owner) == 1


def test_asking_for_a_person_connects_when_open(owner: TestClient) -> None:
    _setup(owner, transfer_number="+13035550199")
    _post(ROOT, {"CallSid": "CAtest1"})
    reply = _post(ROOT + "/turn", {"CallSid": "CAtest1", "SpeechResult": "can I talk to a real person"})
    assert "<Dial" in reply.text and "+13035550199" in reply.text
    after = _post(ROOT + "/dial", {"CallSid": "CAtest1", "DialCallStatus": "no-answer"})
    assert "take a message" in after.text and "<Gather" in after.text


def test_after_hours_takes_a_message_but_an_emergency_still_connects(owner: TestClient) -> None:
    _setup(owner, transfer_number="+13035550199", open_start="00:00", open_end="00:01", open_days="")
    reply = _post(ROOT, {"CallSid": "CAtest1"})
    assert "closed right now" in reply.text
    person = _post(ROOT + "/turn", {"CallSid": "CAtest1", "SpeechResult": "I want a representative"})
    assert "<Dial" not in person.text and "pass on a message" in person.text
    _post(ROOT, {"CallSid": "CAtest2"})
    urgent = _post(ROOT + "/turn", {"CallSid": "CAtest2", "SpeechResult": "I smell gas in my kitchen"})
    assert "<Dial" in urgent.text and "911" in urgent.text and urgent.text.index("911") < urgent.text.index("<Dial")
    with psycopg.connect(MIGRATE) as conn:
        assert conn.execute("SELECT urgent, outcome FROM call_logs WHERE call_sid = 'CAtest2'").fetchone() == (True, "transferred")


def test_silence_gives_up_after_two_tries(owner: TestClient) -> None:
    _setup(owner)
    _post(ROOT, {"CallSid": "CAtest1"})
    assert "did not catch" in _post(ROOT + "/turn", {"CallSid": "CAtest1"}).text
    assert "did not catch" in _post(ROOT + "/turn", {"CallSid": "CAtest1"}).text
    last = _post(ROOT + "/turn", {"CallSid": "CAtest1"})
    assert "could not hear" in last.text and "<Hangup/>" in last.text
    assert _lead_count(owner) == 0


def test_a_turned_off_receptionist_does_not_answer(owner: TestClient) -> None:
    _setup(owner, enabled=False)
    reply = _post(ROOT, {"CallSid": "CAtest1"})
    assert "cannot take calls" in reply.text and "<Gather" not in reply.text


def test_signalwire_calls_need_a_valid_signature(owner: TestClient) -> None:
    _setup(owner)
    anon = TestClient(app)
    assert anon.post(ROOT, content="CallSid=CAtest1", headers={"Content-Type": "application/x-www-form-urlencoded"}).status_code == 403
    bad = anon.post(ROOT, content="CallSid=CAtest1", headers={"X-SignalWire-Signature": "nope", "Content-Type": "application/x-www-form-urlencoded"})
    assert bad.status_code == 403


def test_an_unknown_number_is_hung_up_on() -> None:
    reply = _post(ROOT, {"CallSid": "CAtest1", "To": "+19995550000"})
    assert "<Hangup/>" in reply.text and "<Gather" not in reply.text


def test_only_the_owner_changes_settings_and_numbers_are_checked(owner: TestClient) -> None:
    dispatcher = _client(DISPATCHER)
    assert dispatcher.get("/v1/voice/status").status_code == 200
    assert dispatcher.put("/v1/voice/settings", json={"enabled": False}).status_code == 403
    assert owner.put("/v1/voice/settings", json={"enabled": True}).status_code == 400
    owner.put("/v1/texting/settings", json={"from_number": NUMBER, "quiet_start": "00:00", "quiet_end": "23:59"})
    assert owner.put("/v1/voice/settings", json={"transfer_number": "12345"}).status_code == 400
    assert owner.put("/v1/voice/settings", json={"open_start": "18:00", "open_end": "08:00"}).status_code == 400


class _Clips:
    calls: list[tuple[str, str, float]] = []
    error: Exception | None = None

    def __init__(self, *, api_key: str, model_id: str, client=None, timeout: float = 30.0) -> None:
        self.timeout = timeout

    def mpeg(self, voice_id: str, text: str) -> bytes:
        if _Clips.error is not None:
            raise _Clips.error
        _Clips.calls.append((voice_id, text, self.timeout))
        return b"ID3hailey"


def _play_path(xml: str) -> str:
    from urllib.parse import urlparse

    start = xml.index("<Play>") + len("<Play>")
    url = xml[start : xml.index("</Play>")]
    return urlparse(url).path


def test_a_call_plays_hailey_and_reuses_the_clip(owner: TestClient, monkeypatch) -> None:
    _Clips.calls = []
    _Clips.error = None
    monkeypatch.setenv("ELEVENLABS_API_KEY", "xi-test")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "")
    monkeypatch.setattr("northcrest_api.receptionist_voice.ElevenLabsSynthesizer", _Clips)
    reset_shared_speech()
    _setup(owner)
    first = _post(ROOT, {"CallSid": "CAtest1"})
    assert first.status_code == 200 and "<Play>" in first.text and "Polly.Joanna" not in first.text
    audio = TestClient(app).get(_play_path(first.text))
    assert audio.status_code == 200 and audio.content == b"ID3hailey" and audio.headers["content-type"].startswith("audio/mpeg")
    second = _post(ROOT, {"CallSid": "CAtest2"})
    assert _play_path(second.text) != "" and len(_Clips.calls) == 1
    assert _Clips.calls[0][0] == HAILEY_VOICE_ID and _Clips.calls[0][2] == PHONE_TTS_TIMEOUT_SECONDS
    again = TestClient(app).get(_play_path(first.text))
    assert again.content == b"ID3hailey" and len(_Clips.calls) == 1


def test_an_elevenlabs_error_keeps_the_call_on_say(owner: TestClient, monkeypatch) -> None:
    _Clips.calls = []
    _Clips.error = TimeoutError("slow")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "xi-test")
    monkeypatch.setattr("northcrest_api.receptionist_voice.ElevenLabsSynthesizer", _Clips)
    reset_shared_speech()
    _setup(owner)
    reply = _post(ROOT, {"CallSid": "CAtest1"})
    assert reply.status_code == 200 and "Polly.Joanna" in reply.text and "<Play>" not in reply.text
    assert "automated receptionist" in reply.text


def test_a_missing_elevenlabs_key_keeps_signalwire_say(owner: TestClient) -> None:
    _setup(owner)
    reply = _post(ROOT, {"CallSid": "CAtest1"})
    assert "Polly.Joanna" in reply.text and "<Play>" not in reply.text and "automated receptionist" in reply.text


def test_gas_without_a_transfer_number_saves_an_urgent_lead_if_the_caller_hangs_up(owner: TestClient) -> None:
    _setup(owner, emergency_words="flood")
    _post(ROOT, {"CallSid": "CAtest1"})
    reply = _post(ROOT + "/turn", {"CallSid": "CAtest1", "SpeechResult": "I smell gas in my kitchen"})
    assert "911" in reply.text and "your name" in reply.text and "<Dial" not in reply.text
    ended = _post(ROOT + "/status", {"CallSid": "CAtest1", "CallDuration": "9"})
    assert ended.status_code == 204
    with psycopg.connect(MIGRATE) as conn:
        problem = conn.execute("SELECT problem FROM leads WHERE external_id = 'call:CAtest1'").fetchone()
        urgent = conn.execute("SELECT urgent, lead_id FROM call_logs WHERE call_sid = 'CAtest1'").fetchone()
    assert problem and problem[0].startswith("URGENT:") and "smell gas" in problem[0]
    assert urgent[0] is True and urgent[1]


def test_danger_at_the_name_step_still_saves_the_given_name(owner: TestClient) -> None:
    _setup(owner)
    _post(ROOT, {"CallSid": "CAtest1"})
    _post(ROOT + "/turn", {"CallSid": "CAtest1", "SpeechResult": "the furnace is making a voice test noise"})
    reply = _post(ROOT + "/turn", {"CallSid": "CAtest1", "SpeechResult": "wait, I smell gas"})
    assert "911" in reply.text and "<Hangup/>" in reply.text
    with psycopg.connect(MIGRATE) as conn:
        row = conn.execute("SELECT c.full_name, l.problem FROM leads l JOIN contacts c ON c.id = l.contact_id WHERE l.external_id = 'call:CAtest1'").fetchone()
    assert row and "smell gas" in row[1] and row[0] != "wait, I smell gas"


def test_open_hours_and_emergency_words() -> None:
    settings = {"open_days": "1,2,3,4,5", "open_start": time(8), "open_end": time(18)}
    monday_noon = datetime(2026, 12, 14, 20, 0, tzinfo=timezone.utc)  # 13:00 in Denver
    saturday = datetime(2026, 12, 19, 20, 0, tzinfo=timezone.utc)
    night = datetime(2026, 12, 15, 8, 0, tzinfo=timezone.utc)
    assert is_open(monday_noon, "America/Denver", settings)
    assert not is_open(saturday, "America/Denver", settings)
    assert not is_open(night, "America/Denver", settings)
    assert is_urgent("there is a Gas Leak", "gas leak, smoke") and not is_urgent("tune up please", "gas leak, smoke")
    assert is_urgent("there is a Gas Leak", "") and not is_urgent("the fireplace is not drawing", "fire, smoke")
