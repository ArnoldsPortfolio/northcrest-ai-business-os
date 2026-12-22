"""Wires the phone receptionist to the shared ElevenLabs synthesizer.

The Personal Assistant, its voice budget, and its browser fallback are not on this path.
"""

import os

from northcrest_adapters.elevenlabs_voice import ElevenLabsSynthesizer
from northcrest_assistant.voices import DEFAULT_MODEL_ID, HAILEY_VOICE_ID
from northcrest_sales.receptionist_speech import ClipSource, ReceptionistSpeech, SpeechCache

PHONE_TTS_TIMEOUT_SECONDS = 8.0
_cache = SpeechCache()
_stamp: tuple[str, str, str, str, str] | None = None


class SynthesizerClips:
    """One spoken clip. Vendor errors propagate so the caller can use Say."""

    def __init__(self, synthesizer: ElevenLabsSynthesizer) -> None:
        self._synthesizer = synthesizer

    def clip(self, voice_id: str, text: str) -> bytes:
        return self._synthesizer.mpeg(voice_id, text)


def shared_speech() -> ReceptionistSpeech:
    global _stamp
    stamp = _env_stamp()
    if stamp != _stamp:
        _cache.clear()
        _stamp = stamp
    return _build(stamp)


def reset_shared_speech() -> None:
    """Tests drop a cached clip after the environment changes."""
    global _stamp
    _stamp = None
    _cache.clear()


def _env_stamp() -> tuple[str, str, str, str, str]:
    return (
        _text("ELEVENLABS_API_KEY"),
        _text("ELEVENLABS_VOICE_ID"),
        _text("ELEVENLABS_MODEL_ID"),
        _text("PUBLIC_BASE_URL").rstrip("/"),
        _text("SIGNALWIRE_SIGNING_KEY"),
    )


def _text(name: str) -> str:
    return os.environ.get(name, "").strip()


def _build(stamp: tuple[str, str, str, str, str]) -> ReceptionistSpeech:
    key, voice, model, base, signing = stamp
    clips: ClipSource | None = None
    if key and base and signing:
        clips = SynthesizerClips(ElevenLabsSynthesizer(api_key=key, model_id=model or DEFAULT_MODEL_ID, timeout=PHONE_TTS_TIMEOUT_SECONDS))
    return ReceptionistSpeech(
        voice_id=voice or HAILEY_VOICE_ID,
        base_url=base,
        signing_key=signing,
        clips=clips,
        cache=_cache,
    )
