"""Explainable 0–100 lead score. Thresholds come from the tenant."""

from dataclasses import dataclass

from northcrest_contracts.commands import ScoreLead

_SOON = frozenset({"today", "tomorrow", "this_week"})


@dataclass(frozen=True)
class LeadScore:
    score: int
    tier: str
    reasons: tuple[str, ...]


class LeadScorer:
    """One public operation: turn confirmed slots into a named score."""

    def score(self, command: ScoreLead) -> LeadScore:
        reasons, total = self._points(command)
        capped = min(total, 100)
        tier = self._tier(capped, command.tier_a_min, command.tier_b_min)
        return LeadScore(score=capped, tier=tier, reasons=tuple(reasons))

    def _points(self, command: ScoreLead) -> tuple[list[str], int]:
        reasons: list[str] = []
        total = 0
        total = self._add(reasons, total, "timeline", 30, command.timeline in _SOON)
        total = self._add(reasons, total, "budget", 25, command.budget_cents >= 15_000)
        total = self._add(reasons, total, "decision_maker", 20, command.decision_maker)
        total = self._add(reasons, total, "contact_quality", 15, command.has_phone and command.has_name)
        total = self._add(reasons, total, "referral", 10, command.referral)
        urgent = command.urgency in {"emergency", "standard"}
        return reasons, self._add(reasons, total, "urgency", 10, urgent)

    def _add(self, reasons: list[str], total: int, name: str, points: int, hit: bool) -> int:
        if not hit:
            reasons.append(f"{name}:0")
            return total
        reasons.append(f"{name}:{points}")
        return total + points

    def _tier(self, score: int, tier_a_min: int, tier_b_min: int) -> str:
        if score >= tier_a_min:
            return "A"
        if score >= tier_b_min:
            return "B"
        return "C"
