"""Spend ratios and the new sales clocks. No database."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from northcrest_sales.kpis import SalesKpis
from northcrest_spend.ratios import SpendRatios

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


def test_cost_per_lead_ignores_a_different_source_and_campaign() -> None:
    spend = [{"channel": "web", "campaign": "summer-ac", "amount": Decimal("100")}]
    leads = [_lead("web", "summer-ac", "new", "0") for _ in range(4)]
    leads.append(_lead("web_form", "", "new", "0"))
    leads.append(_lead("web", "emergency", "new", "89"))
    rows = SpendRatios().summarize(spend, leads)
    assert rows[0]["leads"] == 4
    assert rows[0]["cost_per_lead"] == "25.00"
    assert rows[0]["cac"] is None
    assert rows[0]["roas"] == "0.00"


def test_roas_uses_collected_money_not_the_quote() -> None:
    spend = [{"channel": "web", "campaign": "", "amount": Decimal("100")}]
    leads = [_lead("web", "", "won", "89")]
    row = SpendRatios().summarize(spend, leads)[0]
    assert row["roas"] == "0.89"
    assert row["cac"] == "100.00"


def test_speed_and_outstanding() -> None:
    created = NOW - timedelta(hours=4)
    lead = {
        "source": "web",
        "stage": "contacted",
        "created_at": created,
        "contacted_at": NOW,
        "closed_at": None,
        "quote_total": None,
        "quote_from": "none",
    }
    invoices = [
        {"total_amount": Decimal("89.00"), "balance_amount": Decimal("0.00")},
        {"total_amount": Decimal("420.00"), "balance_amount": Decimal("420.00")},
    ]
    numbers = SalesKpis().summarize([lead], [], invoices, NOW)
    assert numbers["speed_to_lead_hours"] == 4
    assert numbers["outstanding"] == "420.00"


def _lead(source: str, campaign: str, stage: str, collected: str) -> dict:
    return {
        "id": f"{source}-{campaign}-{stage}-{collected}",
        "contact_id": f"c-{source}-{campaign}-{collected}",
        "source": source,
        "campaign": campaign,
        "stage": stage,
        "collected": Decimal(collected),
    }
