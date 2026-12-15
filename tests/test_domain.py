"""Unit tests for domain rules. No database."""

from datetime import datetime, time, timezone
from decimal import Decimal

from northcrest_contracts.commands import PriceQuote, ScoreLead, SkuQty
from northcrest_core.consent import ConsentGate, QuietHours
from northcrest_core.quoting import CatalogItem, QuotePricer
from northcrest_core.scoring import LeadScorer
from northcrest_core.visibility import redact_money
from northcrest_core.webhook import sign_body, verify_signature


def test_score_tiers() -> None:
    scorer = LeadScorer()
    hot = scorer.score(
        ScoreLead("this_week", 20000, True, True, True, False, "standard", 70, 40)
    )
    cold = scorer.score(ScoreLead("someday", 0, False, True, False, False, "routine", 70, 40))
    assert hot.tier == "A"
    assert hot.score >= 70
    assert any(reason.startswith("timeline:") for reason in hot.reasons)
    assert cold.tier == "C"


def test_quote_uses_catalog_only() -> None:
    pricer = QuotePricer(
        {
            "AC-DIAG": CatalogItem("AC-DIAG", 8900, 2000, 1, 3),
        }
    )
    priced = pricer.price(PriceQuote((SkuQty("NOPE", 1),), 2500, 50000))
    known = pricer.price(PriceQuote((SkuQty("AC-DIAG", 1),), 2500, 50000))
    assert priced.unknown_sku is True
    assert known.total_cents == 8900
    assert known.unknown_sku is False
    assert isinstance(known.margin_bps, int)


def test_quiet_hours_wrap_midnight() -> None:
    gate = ConsentGate(QuietHours(start=time(21, 0), end=time(8, 0)))
    night = datetime(2026, 12, 12, 22, 30, tzinfo=timezone.utc)
    afternoon = datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc)
    blocked = gate.evaluate(consented=True, suppressed=False, local_now=night)
    allowed = gate.evaluate(consented=True, suppressed=False, local_now=afternoon)
    stopped = gate.evaluate(consented=True, suppressed=True, local_now=afternoon)
    assert blocked.deferred is True
    assert allowed.allowed is True
    assert stopped.reason == "suppressed"


def test_webhook_uses_raw_body() -> None:
    now = datetime(2026, 12, 12, 15, 0, tzinfo=timezone.utc)
    stamp = str(int(now.timestamp()))
    raw = b'{"phone":"7025550101"}'
    signature = sign_body("local-form-secret", stamp, raw)
    assert verify_signature(secret="local-form-secret", timestamp=stamp, body=raw, signature=signature, now=now)
    assert verify_signature(secret="local-form-secret", timestamp=stamp, body=b"{}", signature=signature, now=now) is False


def test_technician_money_hidden() -> None:
    shown = redact_money({"total_amount": Decimal("89.00"), "status": "paid"}, "owner")
    hidden = redact_money({"total_amount": Decimal("89.00"), "status": "paid"}, "technician")
    admin = redact_money({"total_amount": Decimal("89.00"), "status": "paid"}, "admin")
    dispatcher = redact_money({"total_amount": Decimal("89.00"), "status": "paid"}, "dispatcher")
    assert shown["total_amount"] == Decimal("89.00")
    assert dispatcher["total_amount"] == Decimal("89.00")
    assert hidden["total_amount"] is None
    assert hidden["money_hidden"] is True
    assert admin["money_hidden"] is True
