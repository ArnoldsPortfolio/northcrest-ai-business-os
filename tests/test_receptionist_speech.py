"""Phone receptionist speech: Play URLs, HMAC, cache, and Say fallback. No database."""

import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, time, timezone

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")

import pytest
from fastapi.testclient import TestClient
from northcrest_api.main import app
from northcrest_api.receptionist_voice import reset_shared_speech, shared_speech
from northcrest_assistant.voices import HAILEY_VOICE_ID
from northcrest_sales.receptionist_speech import AUDIO_PATH, PlaySigner, SpeechCache, say_markup
from northcrest_sales.voice import VoiceService

BASE = "https://desk.example.test"
KEY = "test-signalwire-key"
HAILEY = HAILEY_VOICE_ID
AUDIO = AUDIO_PATH


class _Clips:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.error: Exception | None = None
        self.audio = b"ID3hailey"

    def clip(self, voice_id: str, text: str) -> bytes:
        if self.error is not None:
            raise self.error
        self.calls.append((voice_id, text))
        return self.audio


class _Synth:
    calls: list[tuple[str, str]] = []

    def __init__(self, *, api_key: str, model_id: str, client=None, timeout: float = 30.0) -> None:
        self.timeout = timeout

    def mpeg(self, voice_id: str, text: str) -> bytes:
        _Synth.calls.append((voice_id, text))
        return b"ID3hailey"


class _Store:
    def settings(self) -> dict:
        return {
            "enabled": True,
            "greeting": "",
            "after_hours_message": "",
            "open_days": "1,2,3,4,5,6,7",
            "open_start": time(0, 0),
            "open_end": time(23, 59),
            "transfer_number": "",
            "emergency_words": "gas",
        }

    def tenant(self) -> dict:
        return {"name": "Summit Peak", "timezone": "America/Denver"}

    def open_call(self, *args, **kwargs) -> dict:
        return {}


def shared_builder(clips, base, signing, voice):
    from northcrest_sales.receptionist_speech import ReceptionistSpeech

    return ReceptionistSpeech(voice_id=voice, base_url=base, signing_key=signing, clips=clips, cache=SpeechCache())


def _noon() -> datetime:
    return datetime(2026, 12, 14, 20, 0, tzinfo=timezone.utc)


def _token(markup: str) -> str:
    start = markup.index("<Play>") + len("<Play>")
    url = markup[start : markup.index("</Play>")]
    return url.rsplit("/", 1)[-1]


@pytest.fixture(autouse=True)
def _reset():
    reset_shared_speech()
    _Synth.calls = []
    yield
    reset_shared_speech()


def test_a_ready_line_is_play_and_a_second_line_hits_the_cache() -> None:
    clips = _Clips()
    speech = shared_builder(clips, BASE, KEY, HAILEY)
    first = speech.markup("Thanks  for calling")
    second = speech.markup("Thanks for calling")
    assert first.startswith("<Play>") and second.startswith("<Play>") and "Polly.Joanna" not in first
    assert BASE + AUDIO_PATH in first and clips.calls == [(HAILEY, "Thanks for calling")]
    served = speech.audio(_token(first))
    assert served.status == 200 and served.body == b"ID3hailey" and served.media_type == "audio/mpeg"
    assert clips.calls == [(HAILEY, "Thanks for calling")]


def test_signature_accepts_the_text_and_rejects_a_change_or_a_late_expiry() -> None:
    signer = PlaySigner(KEY, BASE, clock=lambda: 1_700_000_000)
    token = signer.issue(HAILEY, "Thanks for calling Café")
    assert signer.read(token).status == "valid"
    assert signer.read(token).text == "Thanks for calling Café"
    payload, _, signature = token.partition(".")
    flipped = signature[:-1] + ("0" if signature[-1] != "0" else "1")
    assert signer.read(f"{payload}.{flipped}").status == "invalid"
    body = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    body["t"] = "A different sentence"
    forged = base64.urlsafe_b64encode(json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()).decode().rstrip("=")
    assert signer.read(f"{forged}.{signature}").status == "invalid"
    assert signer.read("not-a-token").status == "invalid"
    later = PlaySigner(KEY, BASE, clock=lambda: 1_700_000_000 + 601)
    assert later.read(token).status == "expired"


def test_a_far_expiry_cannot_be_used_as_an_open_proxy() -> None:
    body = json.dumps({"v": HAILEY, "t": "Hello", "e": 1_000_000 + 10_000}, separators=(",", ":"))
    payload = base64.urlsafe_b64encode(body.encode()).decode().rstrip("=")
    signature = hmac.new(KEY.encode(), payload.encode(), hashlib.sha256).hexdigest()
    assert PlaySigner(KEY, BASE, clock=lambda: 1_000_000).read(f"{payload}.{signature}").status == "invalid"


def test_missing_key_base_or_vendor_falls_back_to_say() -> None:
    clips = _Clips()
    assert "Polly.Joanna" in shared_builder(None, BASE, KEY, HAILEY).markup("Hello")
    assert "<Play>" not in shared_builder(clips, "", KEY, HAILEY).markup("Hello")
    assert "<Play>" not in shared_builder(clips, "desk.example.test", KEY, HAILEY).markup("Hello")
    assert "<Play>" not in shared_builder(clips, BASE, "", HAILEY).markup("Hello")
    assert clips.calls == []
    clips.error = TimeoutError("slow")
    spoken = shared_builder(clips, BASE, KEY, HAILEY).markup("Hello")
    assert spoken == say_markup("Hello") and "<Play>" not in spoken
    clips.error = None
    clips.audio = b""
    assert "<Play>" not in shared_builder(clips, BASE, KEY, HAILEY).markup("Hello")


def test_cache_keeps_each_voice_and_drops_stale_or_oldest_clips() -> None:
    now = [0.0]
    cache = SpeechCache(max_items=2, ttl_seconds=10, clock=lambda: now[0])
    cache.put("voice-one", "Hello", b"a")
    cache.put("voice-two", "Hello", b"b")
    assert cache.get("voice-one", "Hello") == b"a"
    assert cache.get("voice-two", "Hello") == b"b"
    now[0] = 11
    assert cache.get("voice-one", "Hello") is None
    fresh = SpeechCache(max_items=2, ttl_seconds=100, clock=lambda: 0)
    fresh.put("v", "one", b"1")
    fresh.put("v", "two", b"2")
    fresh.get("v", "one")
    fresh.put("v", "three", b"3")
    assert fresh.get("v", "two") is None
    assert fresh.get("v", "one") == b"1" and fresh.get("v", "three") == b"3"


def test_the_receptionist_module_does_not_import_the_personal_assistant() -> None:
    from pathlib import Path

    import northcrest_sales.receptionist_speech as speech

    source = Path(speech.__file__).read_text()
    assert "northcrest_assistant" not in source and "ReplySpeech" not in source


def test_the_script_uses_play_and_say_cannot_drop_the_call() -> None:
    heard: list[str] = []

    def play(text: str) -> str:
        heard.append(text)
        return "<Play>https://example.test/clip.mp3</Play>"

    xml = VoiceService(_Store(), None, now=_noon, speak=play).answer("CA1", "+13035550123", "+13035550177")
    assert "<Play>" in xml and "Polly.Joanna" not in xml and heard and "automated receptionist" in heard[0]
    fallback = VoiceService(_Store(), None, now=_noon).answer("CA1", "+13035550123", "+13035550177")
    assert "Polly.Joanna" in fallback and "automated receptionist" in fallback

    def boom(text: str) -> str:
        raise RuntimeError(text)

    safe = VoiceService(_Store(), None, now=_noon, speak=boom).answer("CA1", "+13035550123", "+13035550177")
    assert "Polly.Joanna" in safe and "<Gather" in safe


def test_audio_route_serves_a_signed_clip_and_rejects_bad_or_old_tokens(monkeypatch) -> None:
    monkeypatch.setenv("ELEVENLABS_API_KEY", "xi-test")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", HAILEY)
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", KEY)
    monkeypatch.setattr("northcrest_api.receptionist_voice.ElevenLabsSynthesizer", _Synth)
    reset_shared_speech()
    token = PlaySigner(KEY, BASE).issue(HAILEY, "Thanks for calling")
    client = TestClient(app)
    good = client.get(f"{AUDIO}/{token}")
    assert good.status_code == 200 and good.content == b"ID3hailey" and good.headers["content-type"].startswith("audio/mpeg")
    assert client.get(f"{AUDIO}/{token}").content == b"ID3hailey"
    assert _Synth.calls == [(HAILEY, "Thanks for calling")]
    broken = token[:-1] + ("0" if token[-1] != "0" else "1")
    invalid = client.get(f"{AUDIO}/{broken}")
    assert invalid.status_code == 403 and invalid.text == "invalid"
    old = PlaySigner(KEY, BASE, clock=lambda: 1_000).issue(HAILEY, "Thanks for calling")
    expired = client.get(f"{AUDIO}/{old}")
    assert expired.status_code == 403 and expired.text == "expired" and len(_Synth.calls) == 1


def test_wiring_defaults_to_hailey_and_say_without_a_key(monkeypatch) -> None:
    monkeypatch.setenv("ELEVENLABS_API_KEY", "xi-test")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "")
    monkeypatch.setenv("PUBLIC_BASE_URL", BASE)
    monkeypatch.setenv("SIGNALWIRE_SIGNING_KEY", KEY)
    monkeypatch.setattr("northcrest_api.receptionist_voice.ElevenLabsSynthesizer", _Synth)
    reset_shared_speech()
    assert "<Play>" in shared_speech().markup("Hello there")
    assert _Synth.calls == [(HAILEY, "Hello there")]
    monkeypatch.setenv("ELEVENLABS_API_KEY", "")
    reset_shared_speech()
    assert shared_speech().markup("Hello there") == say_markup("Hello there")
