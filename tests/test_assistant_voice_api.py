"""Voice route auth, the missing-key fallback, and the per-tenant credit guard."""

import os

import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_assistant.schemas import AudioClip
from northcrest_assistant.voice_budget import VoiceAllowance, VoiceBudget
from northcrest_assistant.voices import HAILEY_NAME, HAILEY_VOICE_ID
from psycopg.rows import dict_row

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")
os.environ["OPENAI_API_KEY"] = ""
os.environ["ELEVENLABS_API_KEY"] = ""

from northcrest_api.assistant_wiring import reset_voice_budget  # noqa: E402
from northcrest_api.main import app  # noqa: E402
from northcrest_db.platform_admin import PlatformAdminAccount  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
TECHNICIAN = "riley.brooks@summitpeak.example"
ADMIN = PlatformAdminAccount.EMAIL
AUDIO = b"\xff\xfb\x90\x00"


class _RecordingSynth:
    calls: list = []

    def __init__(self, *, api_key: str, model_id: str, client=None) -> None:
        self.api_key = api_key
        self.model_id = model_id

    def synthesize(self, request):
        _RecordingSynth.calls.append(request)
        return AudioClip(media_type="audio/mpeg", content=AUDIO)

    def __repr__(self) -> str:
        return "RecordingSynth()"


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "")
    reset_voice_budget()
    return TestClient(app)


@pytest.fixture()
def live_voice(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("ELEVENLABS_API_KEY", "xi-test-secret")
    monkeypatch.setenv("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", HAILEY_VOICE_ID)
    _RecordingSynth.calls = []
    monkeypatch.setattr("northcrest_api.assistant_wiring.ElevenLabsSynthesizer", _RecordingSynth)
    reset_voice_budget()
    return client


def _login(client: TestClient, email: str) -> TestClient:
    response = client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)})
    assert response.status_code == 200, response.text
    return client


def test_missing_key_reports_voice_unavailable(client: TestClient) -> None:
    _login(client, OWNER)
    status = client.get("/v1/assistant/voice")
    assert status.status_code == 200, status.text
    body = status.json()
    assert body["available"] is False
    assert body["fallback"] == "browser"
    assert body["model_id"] == "eleven_multilingual_v2"
    assert body["default_voice_id"] == HAILEY_VOICE_ID
    assert body["voices"] == [{"id": HAILEY_VOICE_ID, "name": HAILEY_NAME}]
    assert "api_key" not in body
    assert "xi-" not in status.text
    spoken = client.post("/v1/assistant/voice", json={"text": "Open leads: 2.", "tenant_id": "ignored"})
    assert spoken.status_code == 503
    assert spoken.json()["detail"] == "Voice unavailable"
    assert "xi-" not in spoken.text


def test_voice_requires_a_session_and_refuses_technician_and_admin(client: TestClient) -> None:
    assert client.get("/v1/assistant/voice").status_code == 401
    _login(client, DISPATCHER)
    assert client.get("/v1/assistant/voice").status_code == 200
    assert client.post("/v1/assistant/voice", json={"text": "Hello"}).status_code == 503
    technician = TestClient(app)
    _login(technician, TECHNICIAN)
    assert technician.get("/v1/assistant/voice").status_code == 403
    assert technician.post("/v1/assistant/voice", json={"text": "Hello"}).status_code == 403
    admin = TestClient(app)
    _login(admin, ADMIN)
    assert admin.get("/v1/assistant/voice").status_code == 403
    assert admin.post("/v1/assistant/voice", json={"text": "Hello"}).status_code == 403


def test_owner_receives_audio_for_the_catalog_voice(live_voice: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    taken: list[str] = []
    original = VoiceBudget.take

    def spy(self, tenant_id: str) -> None:
        taken.append(tenant_id)
        original(self, tenant_id)

    monkeypatch.setattr(VoiceBudget, "take", spy)
    _login(live_voice, OWNER)
    response = live_voice.post(
        "/v1/assistant/voice",
        json={"text": "Open leads: 2.", "voice_id": HAILEY_VOICE_ID, "tenant_id": "not-the-session"},
    )
    assert response.status_code == 200, response.content
    assert response.headers["content-type"].startswith("audio/mpeg")
    assert response.content == AUDIO
    assert b"xi-test-secret" not in response.content
    assert _RecordingSynth.calls[0].text == "Open leads: 2."
    assert _RecordingSynth.calls[0].voice_id == HAILEY_VOICE_ID
    assert taken[0] != "not-the-session"
    with psycopg.connect(MIGRATE, row_factory=dict_row) as conn:
        row = conn.execute("SELECT id::text AS id FROM tenants WHERE slug = 'summit-peak'").fetchone()
    assert taken[0] == row["id"]
    status = live_voice.get("/v1/assistant/voice")
    assert status.json()["available"] is True
    assert "xi-test-secret" not in status.text


def test_dispatcher_can_hear_a_reply(live_voice: TestClient) -> None:
    _login(live_voice, DISPATCHER)
    response = live_voice.post("/v1/assistant/voice", json={"text": "What is open?"})
    assert response.status_code == 200
    assert response.content == AUDIO
    assert _RecordingSynth.calls[0].voice_id == HAILEY_VOICE_ID


def test_unknown_voice_and_long_text_do_not_call_elevenlabs(live_voice: TestClient) -> None:
    _login(live_voice, OWNER)
    unknown = live_voice.post("/v1/assistant/voice", json={"text": "Hello", "voice_id": "not-in-the-catalog"})
    assert unknown.status_code == 400
    assert unknown.json()["detail"] == "That voice is not in the catalog"
    long = live_voice.post("/v1/assistant/voice", json={"text": "x" * 2001})
    assert long.status_code == 400
    assert "too long" in long.json()["detail"]
    empty = live_voice.post("/v1/assistant/voice", json={"text": "   "})
    assert empty.status_code == 400
    assert _RecordingSynth.calls == []


def test_rate_limit_is_per_tenant(live_voice: TestClient) -> None:
    reset_voice_budget(VoiceAllowance(max_characters=2000, max_requests=2, window_seconds=60))
    _login(live_voice, OWNER)
    assert live_voice.post("/v1/assistant/voice", json={"text": "One"}).status_code == 200
    assert live_voice.post("/v1/assistant/voice", json={"text": "Two"}).status_code == 200
    blocked = live_voice.post("/v1/assistant/voice", json={"text": "Three"})
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "Voice is busy. Try again in a minute"
