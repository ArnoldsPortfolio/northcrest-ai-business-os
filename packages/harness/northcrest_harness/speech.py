"""Speech ports for the receptionist and the owner's voice chat. No key means mocks."""

import os
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Heard:
    text: str
    mocked: bool


@dataclass(frozen=True)
class Spoken:
    audio: bytes
    content_type: str
    mocked: bool


class SttPort(Protocol):
    def transcribe(self, audio: bytes) -> Heard: ...


class TtsPort(Protocol):
    def speak(self, text: str) -> Spoken: ...


class MockStt:
    def transcribe(self, audio: bytes) -> Heard:
        _ = audio
        return Heard("mock transcript", True)


class MockTts:
    def speak(self, text: str) -> Spoken:
        return Spoken(text.encode(), "audio/mpeg", True)


class ElevenLabsStt:
    """Scribe. Constructed only when a key exists. Tests do not call transcribe."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def transcribe(self, audio: bytes) -> Heard:
        import httpx

        response = httpx.post(
            "https://api.elevenlabs.io/v1/speech-to-text",
            headers={"xi-api-key": self._api_key},
            files={"file": ("clip.webm", audio, "audio/webm")},
            data={"model_id": "scribe_v1"},
            timeout=30.0,
        )
        response.raise_for_status()
        return Heard(str(response.json().get("text") or ""), False)


class ElevenLabsTts:
    def __init__(self, api_key: str, voice_id: str = "EXAVITQu4vr4xnSDxMaL") -> None:
        self._api_key = api_key
        self._voice_id = voice_id

    def speak(self, text: str) -> Spoken:
        import httpx

        response = httpx.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{self._voice_id}",
            headers={"xi-api-key": self._api_key, "accept": "audio/mpeg"},
            json={"text": text, "model_id": "eleven_multilingual_v2"},
            timeout=30.0,
        )
        response.raise_for_status()
        return Spoken(response.content, "audio/mpeg", False)


class VoiceSession:
    """One hear and one speak. F3 and the owner chat share this. It does not book."""

    def __init__(self, stt: SttPort, tts: TtsPort) -> None:
        self._stt = stt
        self._tts = tts

    def hear(self, audio: bytes) -> str:
        return self._stt.transcribe(audio).text

    def speak(self, text: str) -> Spoken:
        return self._tts.speak(text)


def speech_ports(api_key: str | None = None) -> tuple[SttPort, TtsPort]:
    key = os.environ.get("ELEVENLABS_API_KEY", "") if api_key is None else api_key
    if not str(key).strip():
        return MockStt(), MockTts()
    cleaned = str(key).strip()
    return ElevenLabsStt(cleaned), ElevenLabsTts(cleaned)
