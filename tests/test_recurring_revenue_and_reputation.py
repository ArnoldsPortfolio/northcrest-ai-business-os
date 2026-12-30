"""recurring_revenue_and_reputation (W7): rules, report math, and invariants over every scenario.

The edge cases are the JSON scenarios in tests/scenarios/recurring_revenue_and_reputation/.
"""

import json
import re
from datetime import date
from pathlib import Path

import pytest
from northcrest_workflows.engine.scenario import Scenario
from northcrest_workflows.recurring_revenue_and_reputation import kpis, rules, templates
from northcrest_workflows.recurring_revenue_and_reputation.api import RecurringBody, start_recurring_flow
from northcrest_workflows.recurring_revenue_and_reputation.fakes import World
from northcrest_workflows.recurring_revenue_and_reputation.workflow import HUMAN_ONLY_KINDS, PATHS, WORKFLOW

DIR = Path(__file__).parent / "scenarios" / "recurring_revenue_and_reputation"
SCENARIOS = sorted(DIR.glob("*.json"))
TODAY = date(2026, 12, 30)
EXPECTED_GATES = {"offer_gate", "segment_gate", "campaign_gate", "reply_gate", "credit_gate", "cancel_gate", "price_gate", "ad_gate"}


def test_plan_eligibility() -> None:
    assert rules.plan_eligible({"type": "tune_up", "status": "completed"}, False) == ""
    assert rules.plan_eligible({"type": "install", "status": "completed"}, False) == ""
    assert rules.plan_eligible({"type": "repair", "status": "completed"}, False) == "job_not_eligible"
    assert rules.plan_eligible({"type": "tune_up", "status": "open"}, False) == "job_not_eligible"
    assert rules.plan_eligible({"type": "tune_up", "status": "completed"}, True) == "already_enrolled"


def test_capacity_threshold_is_90_percent() -> None:
    assert rules.surge(0.9) and rules.surge(1.0) and not rules.surge(0.899)


def test_segment_uses_equipment_age_and_last_service_and_sorts() -> None:
    customers = [
        {"id": "b", "equipment": [{"type": "ac", "installed_year": 2012, "last_service": "2026-10-01"}]},  # old
        {"id": "a", "equipment": [{"type": "ac", "installed_year": 2024, "last_service": "2025-05-01"}]},  # not serviced in 330 days
        {"id": "c", "equipment": [{"type": "ac", "installed_year": 2024, "last_service": "2026-10-01"}]},  # new and serviced
        {"id": "d", "equipment": [{"type": "furnace", "installed_year": 2010, "last_service": "2020-01-01"}]},  # wrong type
        {"id": "e", "equipment": [{"type": "ac", "installed_year": 2024}]},  # never serviced
        {"id": "f", "enrolled": True, "equipment": [{"type": "ac", "installed_year": 2000}]},
    ]
    assert rules.build_segment(customers, "seasonal", "ac_tuneup", TODAY) == ["a", "b", "e"]
    assert rules.build_segment(customers, "seasonal", "furnace_tuneup", TODAY) == ["d"]


def test_reactivation_targets_two_years_without_a_job() -> None:
    customers = [{"id": "x", "last_job": "2024-06-01"}, {"id": "y", "last_job": "2026-06-01"}, {"id": "z"}]
    assert rules.build_segment(customers, "reactivation", "", TODAY) == ["x"]


def test_quiet_months_are_the_lowest_volume_in_calendar_order() -> None:
    assert rules.quiet_months({"Jan": 5, "Feb": 9, "Mar": 3, "Apr": 8}) == ["Jan", "Mar"]


@pytest.mark.parametrize(("text", "score"), [("5!", 5), ("2, late", 2), ("thanks", None), ("10", None), ("a 4 out of 5", 4)])
def test_score_parsing(text: str, score: int | None) -> None:
    assert rules.parse_score(text) == score


@pytest.mark.parametrize(
    ("stars", "text", "known", "expected"),
    [
        (5, "Great", True, "high"),
        (3, "ok", True, "low"),
        (4, "good", False, "high"),
        (1, "terrible", False, "suspect"),
        (1, "terrible", True, "low"),
        (5, "my kid got burned", True, "safety_legal"),
        (2, "I will call my lawyer", False, "safety_legal"),
        (4, "there was a gas leak after", True, "safety_legal"),
    ],
)
def test_review_classification(stars: int, text: str, known: bool, expected: str) -> None:
    assert rules.classify_review(stars, text, known) == expected


def test_visit_overdue_only_for_active_plans_past_the_window_with_visits_left() -> None:
    plan = {"status": "active", "visits_done": 0, "visits_required": 2, "visit_due_by": "2026-12-01"}
    assert rules.visit_overdue(plan, TODAY)
    assert not rules.visit_overdue({**plan, "visits_done": 2}, TODAY)
    assert not rules.visit_overdue({**plan, "status": "cancelled"}, TODAY)
    assert not rules.visit_overdue({**plan, "visit_due_by": "2027-02-01"}, TODAY)


def test_plan_report_counts_mrr_and_retention() -> None:
    rows = [
        {"status": "active", "monthly": 29.0, "outcome": "renewed"},
        {"status": "active", "monthly": 29.0},
        {"status": "cancelled", "monthly": 29.0, "outcome": "cancelled"},
        {"status": "lapsed", "monthly": 29.0, "outcome": "lapsed"},
    ]
    assert kpis.plan_report(rows) == {"plan_count": 2, "mrr": 58.0, "retention": 0.3333, "renewed": 1, "lost": 2}
    assert kpis.plan_report([])["retention"] is None


def test_review_texts_follow_platform_rules() -> None:
    """No incentive for a review, and nothing that discourages one. The satisfaction check says reviews are welcome on any site."""
    for text in (templates.PRECHECK, templates.REVIEW_LINK):
        assert not re.search(r"\b(discount|reward|gift|free|coupon|credit|% off|only if)\b", text, re.I)
    assert "review us on any site" in templates.PRECHECK


def test_a_low_score_never_gets_a_text_of_any_kind() -> None:
    spec = json.loads(next(p for p in SCENARIOS if p.name.startswith("10d_")).read_text())
    assert Scenario(spec).play().world.texts == []


def test_every_gate_is_in_the_definition_and_covered_by_a_scenario() -> None:
    gates = {s.key for s in WORKFLOW.steps if s.type == "approval_gate"}
    assert gates == EXPECTED_GATES
    covered = {a["step"] for p in SCENARIOS for a in json.loads(p.read_text())["expect"].get("approvals", [])}
    assert covered >= gates


def test_no_gate_lets_the_system_or_an_agent_approve() -> None:
    assert all(set(s.approvers) <= {"owner", "admin"} for s in WORKFLOW.steps if s.type == "approval_gate")


def test_human_only_paths_and_safety_review_go_to_the_owner() -> None:
    steps = {s.key: s for s in WORKFLOW.steps}
    assert [steps[k].type for k in PATHS["timing"]] == ["auto", "human_only"]
    assert [steps[k].type for k in PATHS["moved"]] == ["auto", "human_only"]
    assert set(HUMAN_ONLY_KINDS) == {"moved", "timing"}
    assert steps["safety_task"].role == "owner"


def test_every_text_is_a_template_sent_with_consent_and_never_to_an_excluded_customer() -> None:
    fixed = [v for k, v in vars(templates).items() if k.isupper() and isinstance(v, str) and v.startswith("Hi")]
    stems = [t.split("{name}")[1].split("{")[0].strip(", ") for t in fixed]
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        seen = Scenario(spec).play()
        cfg = spec["ports"]
        phones = {c["id"]: c.get("phone", "5550100200") for c in cfg["customers"]}
        barred = {phones[c] for c in [*cfg.get("disputes", []), *cfg.get("open_callbacks", []), *cfg.get("stopped", [])] if c in phones}
        for text in seen.world.texts:
            assert text["body"].startswith("Hi") and text["body"].endswith("Reply STOP to opt out."), path.stem
            assert any(s in text["body"] for s in stems), path.stem
            assert cfg.get("default_consent", "ok") == "ok" and text["to"] not in barred, path.stem


def test_a_text_is_never_sent_to_a_phone_that_said_stop() -> None:
    for name in ("05_", "05b_"):
        spec = json.loads(next(p for p in SCENARIOS if p.name.startswith(name)).read_text())
        seen = Scenario(spec).play()
        assert all(seen.world.consent_cfg.get(t["to"]) != "stop" for t in seen.world.texts)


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
    body = RecurringBody(idempotency_key="k1", kind="report")
    first, second = start_recurring_flow(seen.engine, body, dry_run=True), start_recurring_flow(seen.engine, body, dry_run=True)
    assert first["id"] == second["id"]
