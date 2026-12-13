"""Turns one assistant reply into audio. This module does not read the environment or open a socket."""

from dataclasses import dataclass

from northcrest_assistant.errors import VoiceUnavailable
from northcrest_assistant.ports import VoiceSynthesizer
from northcrest_assistant.schemas import AudioClip, SynthesisRequest
from northcrest_assistant.voice_budget import VoiceBudget
from northcrest_assistant.voices import VoiceCatalog


class UnavailableSynthesizer:
    """Used when ELEVENLABS_API_KEY is missing. The desk falls back to browser speech."""

    def synthesize(self, request: SynthesisRequest) -> AudioClip:
        _ = request
        raise VoiceUnavailable()

    def __repr__(self) -> str:
        return "UnavailableSynthesizer()"


@dataclass(frozen=True)
class ReplySpeech:
    synthesizer: VoiceSynthesizer
    catalog: VoiceCatalog
    budget: VoiceBudget
    available: bool
    model_id: str

    def describe(self) -> dict:
        default = self.catalog.default()
        return {
            "available": self.available,
            "fallback": "browser",
            "model_id": self.model_id,
            "default_voice_id": default.voice_id,
            "voices": self.catalog.public(),
        }

    def speak(self, tenant_id: str, text: str, voice_id: str | None) -> AudioClip:
        if not self.available:
            raise VoiceUnavailable()
        cleaned = self.budget.prepare(text)
        voice = self.catalog.resolve(voice_id)
        self.budget.take(tenant_id)
        return self.synthesizer.synthesize(SynthesisRequest(text=cleaned, voice_id=voice.voice_id))
