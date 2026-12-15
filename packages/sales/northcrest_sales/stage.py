"""Move one lead along the sales board. Does not change the capture status."""

from datetime import datetime

STAGES = frozenset({"new", "contacted", "quoted", "won", "lost"})
_CLOSED = frozenset({"won", "lost"})


class LeadStage:
    """Apply one stage word and the dates that word implies."""

    def apply(self, row: dict, stage: str, lost_reason: str, now: datetime) -> dict:
        if stage not in STAGES:
            raise ValueError("unknown stage")
        reason = lost_reason.strip()
        if stage == "lost" and not reason:
            raise ValueError("lost reason required")
        contacted = row.get("contacted_at")
        quoted = row.get("quoted_at")
        closed = row.get("closed_at")
        if stage == "contacted" and contacted is None:
            contacted = now
        if stage == "quoted" and quoted is None:
            quoted = now
        if stage in _CLOSED:
            closed = now
        kept = reason if stage == "lost" else str(row.get("lost_reason") or "")
        return {
            "stage": stage,
            "lost_reason": kept,
            "contacted_at": contacted,
            "quoted_at": quoted,
            "closed_at": closed,
        }
