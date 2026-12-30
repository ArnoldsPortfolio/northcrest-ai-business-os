"""Cash forecast math, job costing, stock rules and credential rules. Pure functions, no I/O."""

import math
from datetime import date, datetime, timedelta

WEEKS = 13
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
PRICE_SPIKE = 0.10
VARIANCE_OWNER = 0.05
MARGIN_TARGET = 0.30
BUSY_JOBS = 3
ALERT_DAYS = (90, 60, 30)
RETURN_WARN_DAYS = 7
REQUIRED = {"refrigerant": ["epa_608"], "gas": ["gas_license"], "backflow": ["backflow_cert"], "electrical": ["electrical_license"]}
COST_ACTIONS = (
    "Delay non-urgent purchase orders",
    "Pause or cut ad spend",
    "Move paid training and vehicle service into the slow weeks",
    "Review overtime and hiring",
)


def money(value: float) -> float:
    return round(float(value) + 1e-9, 2)


def day(text: str) -> date:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).date()


def _week_of(due: date, today: date) -> int | None:
    index = max(0, (due - today).days) // 7
    return index if index < WEEKS else None


def _add_ar(weeks: list[dict], inputs: dict, today: date) -> None:
    for inv in inputs.get("ar", []):
        due = day(inv["due"])
        index = _week_of(due, today)
        if index is not None and inv["status"] in ("sent", "partial"):
            rate = inputs["collect_late"] if due < today else inputs["collect_current"]
            weeks[index]["inflow"] += inv["balance"] * rate


def _add_baseline(weeks: list[dict], inputs: dict) -> None:
    for week in weeks:
        season = inputs["seasonality"][MONTHS[day(week["start"]).month - 1]]
        week["inflow"] += inputs["weekly_new_collections"] * season + inputs["plan_mrr"] * 12 / 52
        week["outflow"] += inputs["overhead_weekly"]


def _add_outflows(weeks: list[dict], inputs: dict, today: date) -> None:
    for item, field in [*((b, "due") for b in inputs.get("bills", [])), *((p, "date") for p in inputs.get("payroll", []))]:
        index = _week_of(day(item[field]), today)
        if index is not None:
            weeks[index]["outflow"] += item["amount"]


def cash_forecast(inputs: dict, today: date) -> list[dict]:
    """Thirteen weeks: AR (overdue at the late rate), plan revenue and new work with seasonality in; bills, payroll and overhead out."""
    weeks = [{"week": i + 1, "start": (today + timedelta(days=7 * i)).isoformat(), "inflow": 0.0, "outflow": 0.0} for i in range(WEEKS)]
    _add_ar(weeks, inputs, today)
    _add_baseline(weeks, inputs)
    _add_outflows(weeks, inputs, today)
    cash = float(inputs["cash"])
    for week in weeks:
        week["inflow"], week["outflow"] = money(week["inflow"]), money(week["outflow"])
        week["net"] = money(week["inflow"] - week["outflow"])
        cash = money(cash + week["net"])
        week["end"] = cash
    return weeks


def shortfalls(weeks: list[dict], minimum: float) -> list[int]:
    return [w["week"] for w in weeks if w["end"] < minimum]


def payroll_weeks(inputs: dict, today: date) -> list[int]:
    return sorted({(_week_of(day(p["date"]), today) or 0) + 1 for p in inputs.get("payroll", []) if _week_of(day(p["date"]), today) is not None})


def accuracy(records: list[dict]) -> dict:
    """How far each past projection was from what happened. Weeks with no actual yet are left out."""
    done = [r for r in records if r.get("actual") is not None]
    if not done:
        return {"weeks": 0, "mape": None, "bias": None, "label": "no data yet"}
    errors = [(r["actual"] - r["projected"]) for r in done]
    scale = [max(abs(r["actual"]), 1.0) for r in done]
    mape = round(sum(abs(e) / s for e, s in zip(errors, scale, strict=True)) / len(done), 4)
    label = "reliable" if mape <= 0.10 else "fair" if mape <= 0.25 else "weak"
    return {"weeks": len(done), "mape": mape, "bias": money(sum(errors) / len(done)), "label": label}


def job_cost(job: dict, rates: dict) -> dict:
    labor = job["hours"] * rates["labor_cost_rate"]
    truck = job.get("drive_hours", 0) * rates["truck_rate"]
    overhead = job["hours"] * rates["overhead_rate"]
    cost = money(labor + job.get("parts_cost", 0) + truck + overhead)
    revenue = money(job["revenue"])
    return {**job, "cost": cost, "margin": round((revenue - cost) / revenue, 4) if revenue else 0.0, "profit": money(revenue - cost)}


def group_margin(rows: list[dict], key: str) -> list[dict]:
    out = []
    for name in sorted({r[key] for r in rows}):
        part = [r for r in rows if r[key] == name]
        revenue, cost = sum(r["revenue"] for r in part), sum(r["cost"] for r in part)
        out.append({key: name, "jobs": len(part), "revenue": money(revenue), "margin": round((revenue - cost) / revenue, 4) if revenue else 0.0})
    return out


def busy_not_profitable(groups: list[dict]) -> list[dict]:
    """A tech or job type with plenty of work whose margin is under target."""
    return [g for g in groups if g["jobs"] >= BUSY_JOBS and g["margin"] < MARGIN_TARGET]


def reorder(items: list[dict], safety_days: int = 3, cycle_days: int = 14) -> list[dict]:
    """Order when on hand is at or under usage across the lead time plus a safety margin. The quantity covers lead time plus one order cycle."""
    out = []
    for it in items:
        point = it["daily_usage"] * (it["lead_days"] + safety_days)
        if it["on_hand"] + it.get("on_order", 0) <= point:
            qty = max(1, math.ceil(it["daily_usage"] * (it["lead_days"] + cycle_days) - it["on_hand"] - it.get("on_order", 0)))
            out.append({"sku": it["sku"], "vendor_id": it["vendor_id"], "qty": qty, "unit_cost": it["unit_cost"], "total": money(qty * it["unit_cost"])})
    return sorted(out, key=lambda o: o["sku"])


def price_change(old: float, new: float) -> float:
    return round((new - old) / old, 4) if old else 0.0


def variance(expected: int, counted: int) -> float:
    return round(abs(counted - expected) / expected, 4) if expected else (1.0 if counted else 0.0)


def days_left(expires: str, today: date) -> int:
    return (day(expires) - today).days


def due_alerts(creds: list[dict], today: date, alerted: set[tuple[str, int]]) -> list[dict]:
    """Each credential alerts once per threshold: 90, 60 and 30 days. An expired one alerts as 0."""
    out = []
    for cred in creds:
        left = days_left(cred["expires"], today)
        crossed = 0 if left < 0 else next((t for t in sorted(ALERT_DAYS) if left <= t), None)
        if crossed is not None and (cred["id"], crossed) not in alerted:
            out.append({"id": cred["id"], "holder": cred["holder"], "kind": cred["kind"], "days_left": left, "threshold": crossed})
    return out


def assignable(job_type: str, creds: list[dict], today: date, exceptions: set[str]) -> dict:
    need = REQUIRED.get(job_type, [])
    held = {c["kind"]: c for c in creds}
    bad = [k for k in need if k not in held or (days_left(held[k]["expires"], today) < 0 and held[k]["id"] not in exceptions)]
    return {"allowed": not bad, "missing": bad}


def bill_key(bill: dict) -> str:
    return f"{bill['vendor_id']}|{bill['number'].strip().lower()}|{money(bill['amount'])}"
