"""Plan count, retention and monthly recurring revenue. Pure; give it plan rows."""

OUTCOMES = ("renewed", "lapsed", "cancelled")


def plan_report(plans: list[dict]) -> dict:
    active = [p for p in plans if p["status"] == "active"]
    decided = [p for p in plans if p.get("outcome") in OUTCOMES]
    renewed = sum(p["outcome"] == "renewed" for p in decided)
    return {
        "plan_count": len(active),
        "mrr": round(sum(p["monthly"] for p in active), 2),
        "retention": round(renewed / len(decided), 4) if decided else None,
        "renewed": renewed,
        "lost": len(decided) - renewed,
    }
