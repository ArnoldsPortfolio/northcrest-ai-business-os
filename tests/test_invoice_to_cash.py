"""invoice_to_cash (W6): invoice math, payment matching, AR metrics, and invariants over every scenario.

The edge cases are the JSON scenarios in tests/scenarios/invoice_to_cash/.
"""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from northcrest_workflows.engine.scenario import Scenario
from northcrest_workflows.invoice_to_cash import kpis, rules, templates
from northcrest_workflows.invoice_to_cash.api import InvoiceBody, start_invoice_flow
from northcrest_workflows.invoice_to_cash.fakes import World
from northcrest_workflows.invoice_to_cash.workflow import HUMAN_ONLY_KINDS, PATHS, WORKFLOW

DIR = Path(__file__).parent / "scenarios" / "invoice_to_cash"
SCENARIOS = sorted(DIR.glob("*.json"))
NOW = datetime(2027, 3, 1, tzinfo=UTC)
EXPECTED_GATES = {
    "diff_gate",
    "latefee_gate",
    "escalate_gate",
    "refund_gate",
    "edit_gate",
    "credit_gate",
    "writeoff_gate",
    "plan_gate",
    "vendor_gate",
    "batch_gate",
    "chargeback_gate",
}


def _inv(status="sent", total=100.0, paid=0.0, due="2027-01-01T00:00:00+00:00", **kw) -> dict:
    base = {
        "id": "inv9",
        "status": status,
        "total": total,
        "paid": paid,
        "balance": round(total - paid, 2),
        "due": due,
        "customer": {"id": "c1", "name": "Sam Ortiz"},
    }
    return {**base, "bill_to": {"name": "Sam Ortiz"}, "sent_at": "2026-12-01T00:00:00+00:00", **kw}


def test_invoice_math_taxes_parts_only_and_exempt_pays_none() -> None:
    job = {"labor": 120, "parts": 67.5, "fees": 89}
    assert rules.build_invoice(job, 0.08, True)["total"] == 281.9
    assert rules.build_invoice(job, 0.08, False)["total"] == 276.5


def test_expected_total_is_the_estimate_plus_change_orders_and_none_without_one() -> None:
    assert rules.expected_total({"total": 281.9, "change_orders": [{"total": 100.0}]}) == 381.9
    assert rules.expected_total(None) is None
    assert rules.differs(300.0, None) and rules.differs(300.0, 281.9) and not rules.differs(281.9, 281.9)


def test_tax_flags() -> None:
    assert rules.tax_flags({"jurisdiction": "other"}) == ["jurisdiction"]
    assert rules.tax_flags({"tax_exempt_claimed": True}) == ["exempt_no_certificate"]
    assert rules.tax_flags({"tax_exempt_claimed": True, "tax_cert": True}) == []


@pytest.mark.parametrize(
    ("payment", "problem"),
    [
        ({"amount": 100.0, "method": "card"}, ""),
        ({"amount": 150.0, "method": "card"}, "more_than_balance"),
        ({"amount": 100.0, "method": "check", "payer_name": "Sam Ortiz"}, ""),
        ({"amount": 90.0, "method": "check", "payer_name": "Sam Ortiz"}, "check_amount_mismatch"),
        ({"amount": 100.0, "method": "check", "payer_name": "Someone Else"}, "payer_mismatch"),
    ],
)
def test_payment_problems(payment: dict, problem: str) -> None:
    assert rules.payment_problem(_inv(), payment) == problem


def test_apply_payment_partial_and_full() -> None:
    assert rules.apply_payment(_inv(), 40.0) == {"balance": 60.0, "paid": 40.0, "status": "partial"}
    assert rules.apply_payment(_inv(), 100.0)["status"] == "paid"


def test_deposit_matching_is_confident_only_with_amount_name_and_reference() -> None:
    invoices = [_inv(), _inv(id="inv8", total=55.0, customer={"id": "c2", "name": "Pat Lee"})]
    strong = rules.match_deposit({"amount": 100.0, "memo": "inv9 ortiz", "payer": ""}, invoices)
    assert strong[0]["invoice_id"] == "inv9" and rules.auto_match(strong)["invoice_id"] == "inv9"
    weak = rules.match_deposit({"amount": 100.0, "memo": "wire", "payer": ""}, invoices)
    assert weak and rules.auto_match(weak) is None
    assert rules.match_deposit({"amount": 1.0, "memo": "nothing", "payer": ""}, invoices) == []


def test_late_fee_and_holiday() -> None:
    assert rules.late_fee(281.9) == 4.23
    assert rules.is_holiday(NOW, ["2027-03-01"]) and not rules.is_holiday(NOW, [])


def test_vendor_bank_change_is_detected() -> None:
    assert rules.vendor_bank_changed({"bank_account": "a"}, {"bank_account": "b"})
    assert not rules.vendor_bank_changed({"bank_account": "a"}, {}) and not rules.vendor_bank_changed({"bank_account": "a"}, {"bank_account": "a"})


def test_ar_aging_forecast_and_the_five_metrics() -> None:
    rows = [
        _inv(due="2027-02-25T00:00:00+00:00", total=100.0),  # 4 days late
        _inv(due="2027-01-01T00:00:00+00:00", total=200.0),  # 59 days late
        _inv(due="2026-10-01T00:00:00+00:00", total=300.0),  # over 90
        _inv(
            status="paid",
            total=100.0,
            paid=100.0,
            sent_at="2027-01-01T00:00:00+00:00",
            paid_at="2027-01-11T00:00:00+00:00",
            job_completed_at="2026-12-31T00:00:00+00:00",
        ),
        _inv(status="written_off", total=50.0, written_off=50.0, sent_at="2027-01-01T00:00:00+00:00"),
    ]
    aging = kpis.ar_aging(rows, NOW)
    assert aging == {"current": 0.0, "1-30": 100.0, "31-60": 200.0, "61-90": 0.0, "over 90": 300.0}
    assert kpis.collection_forecast(aging) == round(100 * 0.85 + 200 * 0.6 + 300 * 0.15, 2)
    m = kpis.cash_metrics(rows, NOW)
    assert m["days_to_cash"] == 10.0 and m["days_to_invoice"] == 1.0 and m["ar_over_30"] == 500.0
    assert m["write_off_rate"] == round(50 / 750, 4) and m["collection_rate"] == round(100 / 750, 4)


def test_empty_books_give_none_not_an_error() -> None:
    m = kpis.cash_metrics([], NOW)
    assert m["collection_rate"] is None and m["days_to_cash"] is None and m["ar_over_30"] == 0


def test_every_gate_is_in_the_definition_and_covered_by_a_scenario() -> None:
    gates = {s.key for s in WORKFLOW.steps if s.type == "approval_gate"}
    assert gates == EXPECTED_GATES
    covered = {a["step"] for p in SCENARIOS for a in json.loads(p.read_text())["expect"].get("approvals", [])}
    assert covered >= gates


def test_no_gate_lets_the_system_or_an_agent_approve() -> None:
    assert all(set(s.approvers) <= {"owner", "admin"} for s in WORKFLOW.steps if s.type == "approval_gate")


def test_human_only_kinds_have_no_automatic_step_beyond_the_flag() -> None:
    steps = {s.key: s for s in WORKFLOW.steps}
    assert [steps[k].type for k in PATHS["judgment"]] == ["human_only"]
    assert [steps[k].type for k in PATHS["dispute"]] == ["auto", "human_only"]
    assert [steps[k].type for k in PATHS["notice"]] == ["auto", "human_only"]
    assert set(HUMAN_ONLY_KINDS) == {"dispute", "notice", "judgment"}


def test_every_text_is_a_template_sent_with_consent_and_never_while_suppressed() -> None:
    fixed = [v for k, v in vars(templates).items() if k.isupper() and isinstance(v, str)]
    stems = [t.split("{name}")[1].split("{")[0].strip(", ") for t in fixed]
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        seen = Scenario(spec).play()
        cfg = spec["ports"]
        for text in seen.world.texts:
            assert cfg.get("consent", {}).get(text["to"], cfg.get("default_consent", "ok")) == "ok", path.stem
            assert text["body"].startswith("Hi") and text["body"].endswith("Reply STOP to opt out."), path.stem
            assert any(s in text["body"] for s in stems), path.stem


def test_nothing_is_texted_after_a_dispute_or_a_stop_notice() -> None:
    dispute = json.loads(next(p for p in SCENARIOS if p.name.startswith("08_")).read_text())
    assert len(Scenario(dispute).play().world.texts) == 1  # only the invoice itself, sent before the dispute
    stopped = json.loads(next(p for p in SCENARIOS if p.name.startswith("18_")).read_text())
    assert Scenario(stopped).play().world.texts == []


def test_dry_run_changes_nothing() -> None:
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        spec["events"] = [{**e, "dry_run": True} for e in spec["events"] if e["do"] == "start"]
        spec["expect"] = {}
        seen = Scenario(spec).play()
        fresh = World(spec["ports"], lambda: None).observe()
        skip = ("kpi", "kpi_events")
        assert {k: v for k, v in seen.world.observe().items() if k not in skip} == {k: v for k, v in fresh.items() if k not in skip}, path.stem


def test_start_is_idempotent_on_the_key() -> None:
    spec = json.loads(SCENARIOS[0].read_text())
    seen = Scenario({**spec, "events": [], "expect": {}}).play()
    body = InvoiceBody(idempotency_key="k1", job_id="j1", customer_id="c1")
    first, second = start_invoice_flow(seen.engine, body, dry_run=True), start_invoice_flow(seen.engine, body, dry_run=True)
    assert first["id"] == second["id"]
