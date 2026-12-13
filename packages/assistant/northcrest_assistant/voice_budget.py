"""Per-tenant credit guard for spoken replies. The tenant id is passed in from the session."""

import threading
from dataclasses import dataclass
from datetime import datetime, timedelta

from northcrest_assistant.errors import VoiceLimited, VoiceRejected
from northcrest_assistant.ports import ClockPort


@dataclass(frozen=True)
class VoiceAllowance:
    max_characters: int
    max_requests: int
    window_seconds: int


class VoiceBudget:
    def __init__(self, allowance: VoiceAllowance, clock: ClockPort) -> None:
        self._allowance = allowance
        self._clock = clock
        self._hits: dict[str, list[datetime]] = {}
        self._lock = threading.Lock()

    def prepare(self, text: str) -> str:
        cleaned = (text or "").strip()
        if not cleaned:
            raise VoiceRejected("Reply text is required")
        if len(cleaned) > self._allowance.max_characters:
            raise VoiceRejected("Reply is too long to speak")
        return cleaned

    def take(self, tenant_id: str) -> None:
        key = (tenant_id or "").strip()
        if not key:
            raise VoiceRejected("Voice is not available for this session")
        with self._lock:
            self._record(key)

    def _record(self, tenant_id: str) -> None:
        now = self._clock.now()
        start = now - timedelta(seconds=self._allowance.window_seconds)
        recent = [stamp for stamp in self._hits.get(tenant_id, []) if stamp > start]
        if len(recent) >= self._allowance.max_requests:
            raise VoiceLimited()
        recent.append(now)
        self._hits[tenant_id] = recent
