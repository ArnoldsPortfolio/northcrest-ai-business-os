"""Consent and quiet-hours gate. Policy sentences are not invented here."""

from dataclasses import dataclass
from datetime import datetime, time
from typing import Protocol


@dataclass(frozen=True)
class QuietHours:
    start: time
    end: time

    def contains(self, local: datetime) -> bool:
        current = local.time()
        if self.start <= self.end:
            return self.start <= current < self.end
        return current >= self.start or current < self.end


@dataclass(frozen=True)
class ConsentDecision:
    allowed: bool
    deferred: bool
    reason: str


class ConsentGate:
    """Allow, block, or defer one outbound channel. Does not send."""

    def __init__(self, quiet: QuietHours) -> None:
        self._quiet = quiet

    def evaluate(
        self,
        *,
        consented: bool,
        suppressed: bool,
        local_now: datetime,
    ) -> ConsentDecision:
        if suppressed:
            return ConsentDecision(False, False, "suppressed")
        if not consented:
            return ConsentDecision(False, False, "no_consent")
        if self._quiet.contains(local_now):
            return ConsentDecision(False, True, "quiet_hours")
        return ConsentDecision(True, False, "allowed")


CHANNELS = frozenset({"sms", "email", "voice"})
OVERRIDE_KEYS = frozenset({"override", "force", "skip_consent", "disable_consent"})


def address_key(channel: str, address: str) -> str:
    """Normalize one address the same way the consent table is matched."""
    if channel == "email":
        return address.strip().lower()
    return "".join(ch for ch in address if ch.isdigit())


class ConsentLookup(Protocol):
    """Whether consent_records grants one channel. Caller flags are not this."""

    def granted(self, channel: str, address: str) -> bool: ...


class NoGrants:
    """Fail closed when no consent table is wired."""

    def granted(self, channel: str, address: str) -> bool:
        return False


class GrantBook:
    """In-memory consent_records for tests. A row is one channel and one address."""

    def __init__(self) -> None:
        self._rows: set[tuple[str, str]] = set()

    def record(self, channel: str, address: str) -> None:
        if channel not in CHANNELS:
            return
        key = address_key(channel, address)
        if key:
            self._rows.add((channel, key))

    def granted(self, channel: str, address: str) -> bool:
        if channel not in CHANNELS:
            return False
        key = address_key(channel, address)
        if not key:
            return False
        return (channel, key) in self._rows
