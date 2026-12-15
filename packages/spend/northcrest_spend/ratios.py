"""Join spend to lead source. Does not query."""

from decimal import Decimal


class SpendRatios:
    """Cost per lead, cost to win, and return. Null when the denominator is zero."""

    def summarize(self, spend: list[dict], leads: list[dict]) -> list[dict]:
        groups: dict[tuple[str, str], dict] = {}
        for row in spend:
            key = (str(row["channel"]).strip().lower(), str(row.get("campaign") or "").strip().lower())
            bucket = groups.setdefault(key, {"channel": key[0], "campaign": key[1], "amount": Decimal("0")})
            bucket["amount"] += Decimal(row["amount"])
        return [_line(bucket, leads) for bucket in groups.values()]


def _line(bucket: dict, leads: list[dict]) -> dict:
    matched = [row for row in leads if _joins(bucket, row)]
    won = [row for row in matched if row.get("stage") == "won"]
    collected = _collected(matched)
    amount = bucket["amount"]
    return {
        "channel": bucket["channel"],
        "campaign": bucket["campaign"],
        "spend": _money(amount),
        "leads": len(matched),
        "won": len(won),
        "cost_per_lead": _divide(amount, len(matched)),
        "cac": _divide(amount, len(won)),
        "roas": _divide(collected, amount) if amount else None,
    }


def _joins(bucket: dict, lead: dict) -> bool:
    if str(lead.get("source") or "").strip().lower() != bucket["channel"]:
        return False
    spend_campaign = bucket["campaign"]
    lead_campaign = str(lead.get("campaign") or "").strip().lower()
    if spend_campaign and lead_campaign:
        return spend_campaign == lead_campaign
    return True


def _collected(leads: list[dict]) -> Decimal:
    seen: set[str] = set()
    total = Decimal("0")
    for row in leads:
        contact = str(row.get("contact_id") or row.get("id") or "")
        if contact in seen:
            continue
        seen.add(contact)
        total += Decimal(row.get("collected") or 0)
    return total


def _divide(amount: Decimal, count) -> str | None:
    if not count:
        return None
    return _money(Decimal(amount) / Decimal(count))


def _money(amount: Decimal) -> str:
    return f"{amount.quantize(Decimal('0.01'))}"
