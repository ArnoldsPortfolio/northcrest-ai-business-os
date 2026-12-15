"""Stage rules and sales numbers. No database."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from northcrest_sales.kpis import SalesKpis
from northcrest_sales.stage import LeadStage

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)


def test_lost_needs_a_reason_and_does_not_touch_capture_status() -> None:
    stage = LeadStage()
    row = {"stage": "new", "status": "qualified", "lost_reason": "", "contacted_at": None, "quoted_at": None, "closed_at": None}
    with pytest.raises(ValueError, match="lost reason"):
        stage.apply(row, "lost", "  ", NOW)
    moved = stage.apply(row, "lost", " Price was high ", NOW)
    assert moved["stage"] == "lost"
    assert moved["lost_reason"] == "Price was high"
    assert moved["closed_at"] == NOW
    assert "status" not in moved


def test_talked_to_stamps_contact_once() -> None:
    stage = LeadStage()
    first = stage.apply(_row(), "contacted", "", NOW)
    again = stage.apply({**_row(), **first}, "contacted", "", NOW + timedelta(days=1))
    assert first["contacted_at"] == NOW
    assert again["contacted_at"] == NOW


def test_seed_money_without_a_won_lead() -> None:
    created = NOW - timedelta(days=1)
    leads = [
        _lead("web", "new", created),
        _lead("call", "new", created),
    ]
    loose = [{"status": "needs_review", "total_amount": Decimal("6800.00")}, {"status": "accepted", "total_amount": Decimal("89.00")}]
    invoices = [
        {"total_amount": Decimal("89.00"), "balance_amount": Decimal("0.00")},
        {"total_amount": Decimal("420.00"), "balance_amount": Decimal("420.00")},
    ]
    numbers = SalesKpis().summarize(leads, loose, invoices, NOW)
    assert numbers["collected"] == "89.00"
    assert numbers["pipeline"] == "6800.00"
    assert numbers["by_source"] == [{"source": "call", "count": 1}, {"source": "web", "count": 1}]
    assert numbers["close_rate"] is None
    assert numbers["average_deal"] is None


def test_close_rate_uses_won_and_lost_only() -> None:
    created = NOW - timedelta(days=2)
    won = _lead("web", "won", created)
    won["quote_from"] = "lead"
    won["quote_total"] = Decimal("100.00")
    won["closed_at"] = created + timedelta(days=1)
    lost = _lead("web", "lost", created)
    lost["closed_at"] = created + timedelta(days=2)
    fresh = _lead("web", "new", created)
    numbers = SalesKpis().summarize([won, lost, fresh], [], [], NOW)
    assert numbers["close_rate"] == 0.5
    assert numbers["average_deal"] == "100.00"
    assert numbers["cycle_days"] == 1.5


def _row() -> dict:
    return {"stage": "new", "lost_reason": "", "contacted_at": None, "quoted_at": None, "closed_at": None}


def _lead(source: str, stage: str, created: datetime) -> dict:
    return {
        "source": source,
        "stage": stage,
        "created_at": created,
        "contacted_at": None,
        "closed_at": None,
        "quote_total": None,
        "quote_from": "none",
    }
