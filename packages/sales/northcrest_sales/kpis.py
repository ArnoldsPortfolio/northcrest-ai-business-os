"""Pure sales numbers. No database and no session."""

from datetime import datetime, timedelta
from decimal import Decimal

_OPEN = frozenset({"new", "contacted", "quoted"})
_QUOTED = frozenset({"quoted", "won", "lost"})
_WINDOW = timedelta(days=30)


class SalesKpis:
    """Rates for the last 30 days. Money uses the invoice and quote rows passed in."""

    def summarize(self, leads: list[dict], loose_quotes: list[dict], invoices: list[dict], now: datetime) -> dict:
        window = [row for row in leads if _recent(row.get("created_at"), now)]
        won = [row for row in window if row.get("stage") == "won"]
        lost = [row for row in window if row.get("stage") == "lost"]
        return {
            "lead_count": len(window),
            "by_source": _by_source(window),
            "collected": _money(_collected(invoices)),
            "pipeline": _money(_pipeline(window, loose_quotes)),
            "contact_rate": _rate(sum(1 for row in window if row.get("contacted_at")), len(window)),
            "quote_rate": _rate(_quoted(window), len(window)),
            "close_rate": _rate(len(won), len(won) + len(lost)),
            "average_deal": _average(won),
            "cycle_days": _cycle(window),
            "speed_to_lead_hours": _speed(window),
            "outstanding": _money(_outstanding(invoices)),
        }


def _recent(created, now: datetime) -> bool:
    if created is None:
        return False
    return created >= now - _WINDOW


def _by_source(leads: list[dict]) -> list[dict]:
    counts: dict[str, int] = {}
    for row in leads:
        key = str(row.get("source") or "").strip().lower()
        counts[key] = counts.get(key, 0) + 1
    return [{"source": key, "count": counts[key]} for key in sorted(counts)]


def _collected(invoices: list[dict]) -> Decimal:
    total = Decimal("0")
    for row in invoices:
        total += Decimal(row["total_amount"]) - Decimal(row["balance_amount"])
    return total


def _outstanding(invoices: list[dict]) -> Decimal:
    return sum((Decimal(row["balance_amount"]) for row in invoices), Decimal("0"))


def _speed(leads: list[dict]) -> float | None:
    hours = []
    for row in leads:
        created = row.get("created_at")
        contacted = row.get("contacted_at")
        if created is None or contacted is None:
            continue
        hours.append((contacted - created).total_seconds() / 3600)
    return _median(hours)


def _pipeline(leads: list[dict], loose_quotes: list[dict]) -> Decimal:
    total = Decimal("0")
    for row in leads:
        if row.get("stage") in _OPEN and row.get("quote_from") == "lead" and row.get("quote_total") is not None:
            total += Decimal(row["quote_total"])
    for row in loose_quotes:
        if str(row.get("status") or "") != "accepted":
            total += Decimal(row["total_amount"])
    return total


def _quoted(leads: list[dict]) -> int:
    return sum(1 for row in leads if row.get("stage") in _QUOTED and row.get("quote_total") is not None)


def _average(won: list[dict]) -> str | None:
    amounts = [Decimal(row["quote_total"]) for row in won if row.get("quote_from") == "lead" and row.get("quote_total") is not None]
    if not amounts:
        return None
    return _money(sum(amounts, Decimal("0")) / Decimal(len(amounts)))


def _cycle(leads: list[dict]) -> float | None:
    days = []
    for row in leads:
        if row.get("stage") not in {"won", "lost"}:
            continue
        closed = row.get("closed_at")
        created = row.get("created_at")
        if closed is None or created is None:
            continue
        days.append((closed - created).total_seconds() / 86400)
    return _median(days)


def _rate(part: int, whole: int) -> float | None:
    if whole == 0:
        return None
    return round(part / whole, 4)


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return round(ordered[mid], 2)
    return round((ordered[mid - 1] + ordered[mid]) / 2, 2)


def _money(amount: Decimal) -> str:
    return f"{amount.quantize(Decimal('0.01'))}"
