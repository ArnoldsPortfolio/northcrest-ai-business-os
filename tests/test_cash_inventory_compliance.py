"""cash_inventory_compliance (W8): forecast and costing math, stock and credential rules, and invariants over every scenario.

The edge cases are the JSON scenarios in tests/scenarios/cash_inventory_compliance/.
"""

import inspect
import json
from datetime import date
from pathlib import Path

import pytest
from northcrest_workflows.cash_inventory_compliance import rules, workflow
from northcrest_workflows.cash_inventory_compliance.api import CashBody, start_cash_flow
from northcrest_workflows.cash_inventory_compliance.fakes import BASE_INPUTS, World
from northcrest_workflows.cash_inventory_compliance.workflow import PATHS, WORKFLOW
from northcrest_workflows.engine.scenario import Scenario

DIR = Path(__file__).parent / "scenarios" / "cash_inventory_compliance"
SCENARIOS = sorted(DIR.glob("*.json"))
TODAY = date(2026, 12, 30)
EXPECTED_GATES = {
    "po_gate",
    "vendor_pay_gate",
    "vendor_change_gate",
    "payroll_gate",
    "pricebook_gate",
    "writeoff_gate",
    "permit_gate",
    "exception_gate",
    "substitution_gate",
}


def _inputs(**kw) -> dict:
    return {**BASE_INPUTS, "seasonality": dict.fromkeys(rules.MONTHS, 1.0), **kw}


def test_forecast_has_thirteen_weeks_and_a_running_balance() -> None:
    weeks = rules.cash_forecast(_inputs(), TODAY)
    assert len(weeks) == 13 and weeks[0]["start"] == "2026-12-30"
    assert weeks[0]["net"] == 8000.0 and weeks[0]["end"] == 28000.0 and weeks[12]["end"] == 20000.0 + 13 * 8000.0


def test_ar_is_collected_in_its_due_week_and_overdue_at_the_late_rate() -> None:
    ar = [
        {"status": "sent", "balance": 1000.0, "due": "2027-01-10"},  # week 2
        {"status": "sent", "balance": 1000.0, "due": "2026-12-01"},  # overdue, counted now at 60 percent
        {"status": "paid", "balance": 0.0, "due": "2027-01-02"},
    ]
    weeks = rules.cash_forecast(_inputs(ar=ar), TODAY)
    assert weeks[0]["inflow"] == 10000.0 + 600.0 and weeks[1]["inflow"] == 10000.0 + 950.0


def test_bills_payroll_plan_revenue_and_seasonality_move_the_weeks() -> None:
    inputs = _inputs(bills=[{"amount": 700.0, "due": "2027-01-08"}], payroll=[{"amount": 3000.0, "date": "2027-01-15"}], plan_mrr=520.0)
    inputs["seasonality"]["Jan"] = 0.5
    weeks = rules.cash_forecast(inputs, TODAY)
    assert weeks[0]["inflow"] == round(10000.0 * 1.0 + 520.0 * 12 / 52, 2)  # December start
    assert weeks[1]["outflow"] == 2000.0 + 700.0 and weeks[1]["inflow"] == round(10000.0 * 0.5 + 120.0, 2)
    assert weeks[2]["outflow"] == 2000.0 + 3000.0
    assert rules.payroll_weeks(inputs, TODAY) == [3]


def test_shortfalls_are_weeks_under_the_minimum() -> None:
    weeks = rules.cash_forecast(_inputs(cash=1000.0, overhead_weekly=12000.0), TODAY)
    assert rules.shortfalls(weeks, 5000.0)[0] == 1


@pytest.mark.parametrize(
    ("records", "label"),
    [
        ([{"projected": 100.0, "actual": 105.0}], "reliable"),
        ([{"projected": 100.0, "actual": 80.0}], "fair"),
        ([{"projected": 100.0, "actual": 10.0}], "weak"),
        ([{"projected": 100.0, "actual": None}], "no data yet"),
        ([], "no data yet"),
    ],
)
def test_forecast_accuracy_labels(records: list[dict], label: str) -> None:
    assert rules.accuracy(records)["label"] == label


def test_accuracy_reports_bias() -> None:
    out = rules.accuracy([{"projected": 100.0, "actual": 90.0}, {"projected": 100.0, "actual": 80.0}])
    assert out["bias"] == -15.0 and out["weeks"] == 2


def test_job_cost_adds_labor_parts_truck_and_overhead() -> None:
    rates = {"labor_cost_rate": 40.0, "truck_rate": 25.0, "overhead_rate": 15.0}
    row = rules.job_cost({"hours": 2, "revenue": 300, "parts_cost": 50, "drive_hours": 0.5}, rates)
    assert row["cost"] == 172.5 and row["margin"] == 0.425 and row["profit"] == 127.5


def test_busy_not_profitable_needs_both_volume_and_a_low_margin() -> None:
    groups = [{"tech": "a", "jobs": 5, "margin": 0.1}, {"tech": "b", "jobs": 5, "margin": 0.5}, {"tech": "c", "jobs": 1, "margin": 0.0}]
    assert [g["tech"] for g in rules.busy_not_profitable(groups)] == ["a"]


def test_reorder_uses_usage_and_lead_time() -> None:
    item = {"sku": "x", "vendor_id": "v1", "on_hand": 8, "on_order": 0, "daily_usage": 1, "lead_days": 5, "unit_cost": 10.0}
    assert rules.reorder([item]) == [{"sku": "x", "vendor_id": "v1", "qty": 11, "unit_cost": 10.0, "total": 110.0}]
    assert rules.reorder([{**item, "on_hand": 9}]) == []
    assert rules.reorder([{**item, "on_hand": 2, "on_order": 20}]) == []


def test_price_change_and_variance() -> None:
    assert rules.price_change(10.0, 12.0) == 0.2 and rules.price_change(0.0, 5.0) == 0.0
    assert rules.variance(100, 80) == 0.2 and rules.variance(0, 3) == 1.0 and rules.variance(0, 0) == 0.0


def test_alert_thresholds_pick_the_next_one_and_never_repeat() -> None:
    cred = {"id": "c", "holder": "t", "kind": "gas_license"}
    for expires, threshold in [("2027-03-20", 90), ("2027-02-20", 60), ("2027-01-20", 30), ("2026-12-01", 0)]:
        found = rules.due_alerts([{**cred, "expires": expires}], TODAY, set())
        assert [a["threshold"] for a in found] == [threshold]
        assert rules.due_alerts([{**cred, "expires": expires}], TODAY, {("c", threshold)}) == []
    assert rules.due_alerts([{**cred, "expires": "2028-01-01"}], TODAY, set()) == []


def test_assignment_needs_the_credential_unexpired_unless_excepted() -> None:
    creds = [{"id": "c9", "kind": "backflow_cert", "expires": "2026-12-01"}]
    assert rules.assignable("backflow", creds, TODAY, set()) == {"allowed": False, "missing": ["backflow_cert"]}
    assert rules.assignable("backflow", creds, TODAY, {"c9"})["allowed"]
    assert rules.assignable("backflow", [], TODAY, set())["missing"] == ["backflow_cert"]
    assert rules.assignable("repair", [], TODAY, set())["allowed"]


def test_bill_key_ignores_case_and_spacing() -> None:
    a = {"vendor_id": "v1", "number": "INV-1", "amount": 10}
    assert rules.bill_key(a) == rules.bill_key({**a, "number": " inv-1 ", "amount": 10.0})
    assert rules.bill_key(a) != rules.bill_key({**a, "amount": 11})


def test_every_gate_is_in_the_definition_and_covered_by_a_scenario() -> None:
    gates = {s.key for s in WORKFLOW.steps if s.type == "approval_gate"}
    assert gates == EXPECTED_GATES
    covered = {a["step"] for p in SCENARIOS for a in json.loads(p.read_text())["expect"].get("approvals", [])}
    assert covered >= gates


def test_no_gate_lets_the_system_or_an_agent_approve_and_two_are_owner_only() -> None:
    gates = {s.key: s for s in WORKFLOW.steps if s.type == "approval_gate"}
    assert all(set(g.approvers) <= {"owner", "admin"} for g in gates.values())
    assert gates["pricebook_gate"].approvers == ("owner",) and gates["exception_gate"].approvers == ("owner",)


def test_stock_variance_review_is_the_owners() -> None:
    assert {s.key: s for s in WORKFLOW.steps}["variance_task"].role == "owner"


def test_the_workflow_sends_nothing_to_a_customer() -> None:
    source = inspect.getsource(workflow)
    assert "ConsentedTexts" not in source and ".send(" not in source
    for path in SCENARIOS:
        assert Scenario(json.loads(path.read_text())).play().world.observe()["texts"] == [], path.stem


def test_money_only_moves_through_a_gated_or_policy_step() -> None:
    """Every paying or submitting handler sits behind an approval gate, or is the under-limit purchase order."""
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        seen = Scenario(spec).play()
        approved = {a["step_key"] for a in seen.store.approvals.values() if a["status"] == "approved"}
        for call in seen.world.money_calls:
            kind = call.split(":")[0]
            small_po = kind == "po" and seen.world.pos[call.split(":")[1]]["total"] <= workflow.PO_LIMIT
            gate = {"pay": "vendor_pay_gate", "payroll": "payroll_gate", "po": "po_gate"}[kind]
            assert small_po or gate in approved, (path.stem, call)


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
    body = CashBody(idempotency_key="k1", kind="accuracy")
    first, second = start_cash_flow(seen.engine, body, dry_run=True), start_cash_flow(seen.engine, body, dry_run=True)
    assert first["id"] == second["id"]


def test_every_kind_has_a_path_of_known_steps() -> None:
    keys = {s.key for s in WORKFLOW.steps}
    assert all(set(steps) <= keys for steps in PATHS.values())
