"""Consent and quiet-hours gate. Policy sentences are not invented here."""

from dataclasses import dataclass
from datetime import datetime, time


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
