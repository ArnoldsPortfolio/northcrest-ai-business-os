"""Plan eligibility, segments, capacity, review reading and timing. Pure functions, no I/O."""

import re
from datetime import date, datetime

SURGE_UTILIZATION = 0.9
SEGMENT_GATE_SIZE = 200
PLAN_JOBS = ("tune_up", "install")
SEASONS = {"ac_tuneup": "ac", "furnace_tuneup": "furnace", "water_heater_flush": "water_heater"}
DUE_AFTER_DAYS = 330
OLD_EQUIPMENT_YEARS = 10
LAPSED_DAYS = 730
SAFETY_LEGAL = re.compile(
    r"\b(lawsuit|lawyer|attorney|sue|suing|legal action|injur\w*|hospital|fire|gas leak|carbon monoxide|unsafe|burn(ed|ing)?|shock(ed)?|electrocut\w*)\b", re.I
)


def _day(text: str) -> date:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).date()


def plan_eligible(job: dict, enrolled: bool) -> str:
    """An empty string when the customer should get the offer, otherwise the reason they should not."""
    if job.get("type") not in PLAN_JOBS or job.get("status") != "completed":
        return "job_not_eligible"
    return "already_enrolled" if enrolled else ""


def surge(utilization: float) -> bool:
    return utilization >= SURGE_UTILIZATION


def _equipment_due(item: dict, today: date) -> bool:
    last = _day(item["last_service"]) if item.get("last_service") else None
    old = today.year - int(item.get("installed_year", today.year)) >= OLD_EQUIPMENT_YEARS
    return old or last is None or (today - last).days >= DUE_AFTER_DAYS


def build_segment(customers: list[dict], purpose: str, season: str, today: date) -> list[str]:
    """Customers whose equipment is due for the season (old, or not serviced in 330 days), or who have lapsed. Sorted so the list never reorders."""
    chosen = []
    for cust in customers:
        if cust.get("enrolled"):
            continue
        if purpose == "reactivation":
            hit = cust.get("last_job") and (today - _day(cust["last_job"])).days >= LAPSED_DAYS
        else:
            hit = any(i["type"] == SEASONS.get(season) and _equipment_due(i, today) for i in cust.get("equipment", []))
        if hit:
            chosen.append(cust["id"])
    return sorted(chosen)


def quiet_months(volumes: dict[str, int], count: int = 2) -> list[str]:
    """The months with the least historical work, in calendar order. A promotion goes there; it is only a proposal."""
    order = sorted(volumes, key=lambda m: (volumes[m], m))[:count]
    calendar = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    return sorted(order, key=lambda m: calendar.index(m) if m in calendar else 99)


def parse_score(text: str) -> int | None:
    found = re.search(r"\b([1-5])\b", text or "")
    return int(found.group(1)) if found else None


def classify_review(stars: int, text: str, known_reviewer: bool) -> str:
    """safety_legal and suspect are checked first because a person, not a template, answers them."""
    if SAFETY_LEGAL.search(text or ""):
        return "safety_legal"
    if not known_reviewer and stars <= 2:
        return "suspect"
    return "low" if stars <= 3 else "high"


def visit_overdue(plan: dict, today: date) -> bool:
    return plan["status"] == "active" and plan["visits_done"] < plan["visits_required"] and today > _day(plan["visit_due_by"])


def money_price(price: float, discount_pct: float) -> float:
    return round(price * (1 - discount_pct) + 1e-9, 2)
