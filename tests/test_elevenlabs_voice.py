"""ElevenLabs adapter, catalog, and credit guard. HTTP is mocked. No key leaves the adapter."""

from datetime import datetime, timedelta, timezone

import pytest
from northcrest_adapters.elevenlabs_voice import ElevenLabsSynthesizer
from northcrest_api.assistant_wiring import build_voice_binding
from northcrest_assistant.clock import SystemClock
from northcrest_assistant.errors import VoiceLimited, VoiceRejected, VoiceUnavailable, VoiceUpstreamError
from northcrest_assistant.schemas import AudioClip, SynthesisRequest
from northcrest_assistant.speech import ReplySpeech, UnavailableSynthesizer
from northcrest_assistant.voice_budget import VoiceAllowance, VoiceBudget
from northcrest_assistant.voices import (
    DEFAULT_MODEL_ID,
    HAILEY_NAME,
    HAILEY_VOICE_ID,
    VoiceCatalog,
    VoiceEntry,
)

HAILEY = HAILEY_VOICE_ID


class _Clock:
    def __init__(self, moment: datetime) -> None:
        self.moment = moment

    def now(self) -> datetime:
        return self.moment


class _Stream:
    def __init__(self, status: int, chunks: tuple[bytes, ...]) -> None:
        self.status_code = status
        self._chunks = chunks

    def __enter__(self) -> "_Stream":
        return self

    def __exit__(self, *args) -> bool:
        return False

    def read(self) -> bytes:
        return b""

    def iter_bytes(self):
        yield from self._chunks


class _Client:
    def __init__(self, status: int = 200, chunks: tuple[bytes, ...] = (b"\xff\xfb", b"\x90\x00")) -> None:
        self.status = status
        self.chunks = chunks
        self.calls: list[dict] = []

    def stream(self, method, url, headers=None, json=None, params=None):
        self.calls.append({"method": method, "url": url, "headers": headers, "json": json, "params": params})
        return _Stream(self.status, self.chunks)


def test_adapter_calls_the_streaming_endpoint_and_hides_the_key() -> None:
    client = _Client()
    synth = ElevenLabsSynthesizer(api_key="xi-secret", model_id="eleven_multilingual_v2", client=client)
    clip = synth.synthesize(SynthesisRequest(text="Open leads: 2.", voice_id=HAILEY))
    assert clip.media_type == "audio/mpeg"
    assert clip.content == b"\xff\xfb\x90\x00"
    call = client.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == f"https://api.elevenlabs.io/v1/text-to-speech/{HAILEY}/stream"
    assert call["headers"]["xi-api-key"] == "xi-secret"
    assert call["headers"]["accept"] == "audio/mpeg"
    assert call["json"]["model_id"] == "eleven_multilingual_v2"
    assert call["json"]["text"] == "Open leads: 2."
    assert call["params"]["output_format"] == "mp3_44100_128"
    assert call["params"]["optimize_streaming_latency"] == "0"
    assert "xi-secret" not in repr(synth)
    assert "xi-secret" not in call["url"]


def test_mpeg_uses_the_same_stream_and_honors_timeout(monkeypatch) -> None:
    seen: dict = {}

    class FakeClient:
        def __init__(self, timeout: float) -> None:
            seen["timeout"] = timeout

        def __enter__(self) -> "FakeClient":
            return self

        def __exit__(self, *args) -> bool:
            return False

        def stream(self, method, url, headers=None, json=None, params=None):
            seen["url"] = url
            seen["text"] = json["text"]
            return _Stream(200, (b"abc",))

    monkeypatch.setattr("northcrest_adapters.elevenlabs_voice.httpx.Client", FakeClient)
    synth = ElevenLabsSynthesizer(api_key="xi-secret", model_id=DEFAULT_MODEL_ID, timeout=8)
    assert synth.mpeg(HAILEY, "Thanks for calling") == b"abc"
    assert seen["timeout"] == 8
    assert seen["text"] == "Thanks for calling"
    assert str(seen["url"]).endswith(f"/{HAILEY}/stream")


def test_model_id_is_configurable() -> None:
    client = _Client()
    synth = ElevenLabsSynthesizer(api_key="xi-secret", model_id="eleven_turbo_v2_5", client=client)
    synth.synthesize(SynthesisRequest(text="Hi", voice_id=HAILEY))
    assert client.calls[0]["json"]["model_id"] == "eleven_turbo_v2_5"


def test_upstream_failure_does_not_return_audio() -> None:
    client = _Client(status=401, chunks=(b"secret body",))
    synth = ElevenLabsSynthesizer(api_key="xi-secret", model_id=DEFAULT_MODEL_ID, client=client)
    with pytest.raises(VoiceUpstreamError) as caught:
        synth.synthesize(SynthesisRequest(text="Hi", voice_id=HAILEY))
    assert "secret" not in str(caught.value)
    assert "xi-secret" not in str(caught.value)


def test_empty_key_cannot_construct_the_adapter() -> None:
    with pytest.raises(VoiceUnavailable):
        ElevenLabsSynthesizer(api_key="   ", model_id=DEFAULT_MODEL_ID)


def test_catalog_keeps_one_voice_and_can_hold_more() -> None:
    single = VoiceCatalog.one(HAILEY, HAILEY_NAME)
    assert single.resolve(None).name == HAILEY_NAME
    assert single.resolve(HAILEY).voice_id == HAILEY
    assert single.public() == [{"id": HAILEY, "name": HAILEY_NAME}]
    with pytest.raises(VoiceRejected):
        single.resolve("not-in-the-catalog")
    pair = VoiceCatalog((VoiceEntry(HAILEY, HAILEY_NAME), VoiceEntry("voice-two", "Other")))
    assert pair.resolve("voice-two").name == "Other"
    assert pair.default().voice_id == HAILEY


def test_budget_caps_characters_and_rate_per_tenant() -> None:
    clock = _Clock(datetime(2026, 12, 13, tzinfo=timezone.utc))
    budget = VoiceBudget(VoiceAllowance(max_characters=10, max_requests=2, window_seconds=60), clock)
    assert budget.prepare("  hello  ") == "hello"
    with pytest.raises(VoiceRejected):
        budget.prepare("x" * 11)
    with pytest.raises(VoiceRejected):
        budget.prepare("   ")
    budget.take("tenant-a")
    budget.take("tenant-a")
    with pytest.raises(VoiceLimited):
        budget.take("tenant-a")
    budget.take("tenant-b")
    clock.moment += timedelta(seconds=61)
    budget.take("tenant-a")


def test_speech_rejects_an_unknown_voice_before_synthesis() -> None:
    seen: list[SynthesisRequest] = []

    class _Synth:
        def synthesize(self, request: SynthesisRequest) -> AudioClip:
            seen.append(request)
            return AudioClip(media_type="audio/mpeg", content=b"ok")

    catalog = VoiceCatalog((VoiceEntry(HAILEY, HAILEY_NAME), VoiceEntry("voice-two", "Other")))
    budget = VoiceBudget(VoiceAllowance(max_characters=100, max_requests=5, window_seconds=60), SystemClock())
    speech = ReplySpeech(_Synth(), catalog, budget, True, DEFAULT_MODEL_ID)
    clip = speech.speak("tenant-1", "  Hello  ", "voice-two")
    assert clip.content == b"ok"
    assert seen[0].voice_id == "voice-two"
    assert seen[0].text == "Hello"
    with pytest.raises(VoiceRejected):
        speech.speak("tenant-1", "Hello", "missing")
    assert len(seen) == 1


def test_missing_key_binding_reports_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ELEVENLABS_API_KEY", "   ")
    monkeypatch.setenv("ELEVENLABS_MODEL_ID", " ")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", HAILEY)
    speech = build_voice_binding()
    described = speech.describe()
    assert described["available"] is False
    assert described["fallback"] == "browser"
    assert described["model_id"] == DEFAULT_MODEL_ID
    assert described["default_voice_id"] == HAILEY
    assert described["voices"] == [{"id": HAILEY, "name": HAILEY_NAME}]
    assert isinstance(speech.synthesizer, UnavailableSynthesizer)
    assert "api_key" not in described
    with pytest.raises(VoiceUnavailable):
        speech.speak("tenant-1", "Hello", None)


def test_live_binding_uses_the_configured_model_and_hides_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ELEVENLABS_API_KEY", "xi-secret-value")
    monkeypatch.setenv("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", HAILEY)
    speech = build_voice_binding()
    assert speech.available is True
    assert speech.model_id == "eleven_multilingual_v2"
    assert isinstance(speech.synthesizer, ElevenLabsSynthesizer)
    assert speech.synthesizer.model_id == "eleven_multilingual_v2"
    assert "xi-secret-value" not in repr(speech)
    assert "xi-secret-value" not in repr(speech.synthesizer)
    assert "xi-secret-value" not in str(speech.describe())


def test_a_refused_voice_says_why_without_echoing_the_vendor() -> None:
    for status, words in ((401, "API key"), (402, "paid"), (404, "ELEVENLABS_VOICE_ID"), (429, "credits")):
        client = _Client(status=status, chunks=(b"xi-secret body",))
        synth = ElevenLabsSynthesizer(api_key="xi-secret", model_id=DEFAULT_MODEL_ID, client=client)
        with pytest.raises(VoiceUpstreamError) as caught:
            synth.synthesize(SynthesisRequest(text="Hi", voice_id=HAILEY))
        assert words in caught.value.reason
        assert "xi-secret" not in caught.value.reason
