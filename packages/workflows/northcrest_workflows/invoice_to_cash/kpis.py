"""AR aging, cash-collection forecast and the five cash metrics. Pure; give it invoice rows and today's date."""

from datetime import datetime

BUCKETS = (("current", None, 0), ("1-30", 1, 30), ("31-60", 31, 60), ("61-90", 61, 90), ("over 90", 91, None))
COLLECT_30_DAYS = {"current": 0.95, "1-30": 0.85, "31-60": 0.6, "61-90": 0.35, "over 90": 0.15}
OPEN = ("sent", "partial")


def _day(text: str):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _bucket(days_late: int) -> str:
    for name, low, high in BUCKETS:
        if (low is None or days_late >= low) and (high is None or days_late <= high):
            return name
    return "over 90"


def ar_aging(invoices: list[dict], now: datetime) -> dict:
    out = {name: 0.0 for name, _, _ in BUCKETS}
    for inv in invoices:
        if inv["status"] in OPEN:
            name = _bucket(max(0, (now - _day(inv["due"])).days))
            out[name] = round(out[name] + inv["balance"], 2)
    return out


def collection_forecast(aging: dict) -> float:
    """What we expect to collect in the next 30 days, from the share of each bucket that usually pays."""
    return round(sum(aging[name] * COLLECT_30_DAYS[name] for name in aging), 2)


def _avg(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


def cash_metrics(invoices: list[dict], now: datetime) -> dict:
    sent = [i for i in invoices if i.get("sent_at")]
    to_invoice = [(_day(i["sent_at"]) - _day(i["job_completed_at"])).total_seconds() / 86400 for i in sent if i.get("job_completed_at")]
    to_cash = [(_day(i["paid_at"]) - _day(i["sent_at"])).total_seconds() / 86400 for i in sent if i.get("paid_at")]
    billed = sum(i["total"] for i in sent)
    collected = sum(i["paid"] for i in sent)
    written = sum(i.get("written_off", 0) for i in sent)
    over_30 = round(sum(i["balance"] for i in sent if i["status"] in OPEN and (now - _day(i["due"])).days > 30), 2)
    return {
        "days_to_invoice": _avg(to_invoice),
        "days_to_cash": _avg(to_cash),
        "ar_over_30": over_30,
        "collection_rate": round(collected / billed, 4) if billed else None,
        "write_off_rate": round(written / billed, 4) if billed else None,
    }


def ar_dashboard(invoices: list[dict], now: datetime) -> dict:
    aging = ar_aging(invoices, now)
    return {"aging": aging, "forecast_30_days": collection_forecast(aging), "metrics": cash_metrics(invoices, now)}
