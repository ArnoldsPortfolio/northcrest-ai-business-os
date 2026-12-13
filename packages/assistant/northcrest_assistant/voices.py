"""Voice catalog. One entry is wired today. More entries can be added without a new route."""

from dataclasses import dataclass

from northcrest_assistant.errors import VoiceRejected

HAILEY_VOICE_ID = "VrUPKj92idNr4XrmO032"
HAILEY_NAME = "Hailey"
DEFAULT_MODEL_ID = "eleven_multilingual_v2"
DEFAULT_MAX_CHARACTERS = 2000
DEFAULT_RATE_LIMIT = 20
DEFAULT_WINDOW_SECONDS = 60


@dataclass(frozen=True)
class VoiceEntry:
    voice_id: str
    name: str


class VoiceCatalog:
    def __init__(self, entries: tuple[VoiceEntry, ...]) -> None:
        if not entries:
            raise ValueError("Voice catalog needs at least one voice")
        self._entries = entries
        self._by_id = {entry.voice_id: entry for entry in entries}

    @classmethod
    def one(cls, voice_id: str, name: str) -> "VoiceCatalog":
        return cls((VoiceEntry(voice_id=voice_id, name=name),))

    def default(self) -> VoiceEntry:
        return self._entries[0]

    def entries(self) -> tuple[VoiceEntry, ...]:
        return self._entries

    def resolve(self, voice_id: str | None) -> VoiceEntry:
        chosen = (voice_id or "").strip()
        if not chosen:
            return self.default()
        found = self._by_id.get(chosen)
        if found is None:
            raise VoiceRejected("That voice is not in the catalog")
        return found

    def public(self) -> list[dict]:
        return [{"id": entry.voice_id, "name": entry.name} for entry in self._entries]


def voice_name(voice_id: str) -> str:
    if voice_id == HAILEY_VOICE_ID:
        return HAILEY_NAME
    return "Custom"
