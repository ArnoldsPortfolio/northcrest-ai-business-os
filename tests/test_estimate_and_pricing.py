"""estimate_and_pricing (W5): price book and margin math, message reading, the dashboard, and invariants over every scenario.

The edge cases are the JSON scenarios in tests/scenarios/estimate_and_pricing/.
"""

import json
from pathlib import Path

import pytest
from northcrest_workflows.engine.scenario import Scenario
from northcrest_workflows.estimate_and_pricing import pricebook, rules, templates
from northcrest_workflows.estimate_and_pricing.api import EstimateBody, estimate_card, start_estimate_flow
from northcrest_workflows.estimate_and_pricing.dashboard import pricing_health
from northcrest_workflows.estimate_and_pricing.fakes import World
from northcrest_workflows.estimate_and_pricing.workflow import KEY, PATHS, WORKFLOW

DIR = Path(__file__).parent / "scenarios" / "estimate_and_pricing"
SCENARIOS = sorted(DIR.glob("*.json"))
BOOK = pricebook.DEFAULT_BOOK
EXPECTED_GATES = {
    "send_gate",
    "discount_gate",
    "margin_gate",
    "financing_gate",
    "custom_gate",
    "validity_gate",
    "discount_request_gate",
    "revise_gate",
    "requote_gate",
    "refund_gate",
    "pricebook_gate",
}


def test_tiers_are_priced_from_labor_parts_markup_trip_and_tax_on_parts() -> None:
    good = pricebook.option(BOOK, "capacitor_swap", "good")
    assert (good["subtotal"], good["tax"], good["total"]) == (246.5, 3.0, 249.5)
    assert good["margin"] == pytest.approx((246.5 - 115.0) / 246.5, abs=1e-4)


def test_discount_lowers_margin_and_total() -> None:
    plain, cut = pricebook.option(BOOK, "capacitor_swap", "better"), pricebook.option(BOOK, "capacitor_swap", "better", 0.10)
    assert cut["total"] < plain["total"] and cut["margin"] < plain["margin"]


def test_a_tax_exempt_customer_pays_no_tax() -> None:
    assert pricebook.option(BOOK, "capacitor_swap", "better", taxable=False)["tax"] == 0.0


def test_floor_check_names_the_tiers_below_the_floor() -> None:
    assert pricebook.below_floor(BOOK, pricebook.options(BOOK, "furnace_replace", 0.15)) == ["good", "better", "best"]
    assert pricebook.below_floor(BOOK, pricebook.options(BOOK, "capacitor_swap")) == []


def test_a_custom_line_changes_the_total_and_margin() -> None:
    opt = pricebook.with_custom(pricebook.option(BOOK, "capacitor_swap", "better"), [pricebook.custom_line("Attic access", 150, 40)])
    assert opt["total"] == 431.9 and opt["lines"][-1]["kind"] == "custom"


def test_price_book_edit_is_owner_only_versioned_and_keeps_the_old_one() -> None:
    new = pricebook.edit(BOOK, {"labor_rate": 130.0}, "owner")
    assert (new["version"], new["labor_rate"], BOOK["version"], BOOK["labor_rate"]) == (2, 130.0, 1, 120.0)
    for role in ("admin", "dispatcher", "technician", "agent"):
        with pytest.raises(PermissionError):
            pricebook.edit(BOOK, {"labor_rate": 1.0}, role)


def test_job_notes_match_a_flat_rate_task_or_nothing() -> None:
    assert pricebook.match_task(BOOK, "The capacitor looks bad") == "capacitor_swap"
    assert pricebook.match_task(BOOK, "strange smell") == ""


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Another company quoted me less", "competitor"),
        ("can you beat their price", "competitor"),
        ("Can you take 10% off?", "discount"),
        ("any discount available", "discount"),
        ("what time do you open", "other"),
    ],
)
def test_customer_messages_are_classified(text: str, expected: str) -> None:
    assert rules.classify_message(text) == expected


@pytest.mark.parametrize(
    ("text", "ok"),
    [("yes $281.90", True), ("Yes, 281.90 works", True), ("ok", False), ("yes", False), ("yes $300", False), ("281.90", False), ("yes 1,281.90", False)],
)
def test_approval_needs_a_yes_and_the_exact_total(text: str, ok: bool) -> None:
    assert rules.explicit_approval(text, 281.90) is ok


def test_thousands_separator_totals_are_read() -> None:
    assert rules.explicit_approval("yes $4,049.00", 4049.0)


def test_dashboard_reports_win_rate_margin_discounts_and_tech_close_rate() -> None:
    rows = [
        {"status": "accepted", "total": 300, "margin": 0.5, "discount": 0, "tech": "a"},
        {"status": "declined", "total": 400, "margin": 0.4, "discount": 20, "tech": "a"},
        {"status": "accepted", "total": 2000, "margin": 0.3, "discount": 0, "tech": "b"},
        {"status": "sent", "total": 2100, "margin": 0.3, "discount": 0, "tech": "b"},
        {"status": "superseded", "total": 9999, "margin": 0.0, "discount": 0, "tech": "b"},
    ]
    out = pricing_health(rows)
    bands = {b["band"]: b for b in out["win_rate_by_band"]}
    assert bands["under $500"]["win_rate"] == 0.5 and bands["$1,500 to $5,000"]["win_rate"] == 1.0 and bands["$500 to $1,500"]["win_rate"] is None
    assert out["average_margin"] == pytest.approx(0.375) and out["discount_frequency"] == 0.25
    assert {t["tech"]: t["close_rate"] for t in out["tech_close_rate"]} == {"a": 0.5, "b": 1.0}
    assert (out["decided"], out["open"]) == (3, 1)


def test_dashboard_with_no_estimates_is_empty_not_an_error() -> None:
    out = pricing_health([])
    assert out["average_margin"] is None and out["discount_frequency"] is None and out["tech_close_rate"] == []


def test_the_customer_card_never_shows_cost_or_margin() -> None:
    world = World({}, lambda: None)
    est_id = world.create_estimate({"customer": {}, "task": "capacitor_swap", "options": pricebook.options(BOOK, "capacitor_swap"), "status": "sent"}, "k")
    card = estimate_card(world.estimate(est_id))
    assert "margin" not in json.dumps(card) and "cost" not in json.dumps(card)


def test_every_gate_is_in_the_definition_and_covered_by_a_scenario() -> None:
    gates = {s.key for s in WORKFLOW.steps if s.type == "approval_gate"}
    assert gates == EXPECTED_GATES
    covered = {a["step"] for p in SCENARIOS for a in json.loads(p.read_text())["expect"].get("approvals", [])}
    assert covered >= gates - {"refund_gate"}  # the refund gate is covered by an approve event, checked next


def test_the_refund_gate_is_exercised_by_a_scenario() -> None:
    spec = json.loads(next(p for p in SCENARIOS if p.name.startswith("18b_")).read_text())
    assert any(e.get("step") == "refund_gate" for e in spec["events"])


def test_every_gate_can_only_be_answered_by_a_human_role_and_price_book_by_the_owner_alone() -> None:
    gates = {s.key: s for s in WORKFLOW.steps if s.type == "approval_gate"}
    assert all(set(g.approvers) <= {"owner", "admin"} for g in gates.values())
    assert gates["pricebook_gate"].approvers == ("owner",)


def test_every_step_in_a_path_exists_and_only_the_estimator_decides_prices() -> None:
    keys = {s.key for s in WORKFLOW.steps}
    assert all(set(steps) <= keys for steps in PATHS.values())
    assert {s.key for s in WORKFLOW.steps if s.type == "human_only"} == {
        "estimator_task",
        "coverage_task",
        "bid_task",
        "competitor_task",
        "discount_task",
        "financing_task",
    }


def test_competitor_and_commercial_paths_have_no_automatic_step_that_sends_or_prices() -> None:
    steps = {s.key: s for s in WORKFLOW.steps}
    assert [steps[k].type for k in PATHS["competitor"]] == ["human_only"]
    assert [steps[k].type for k in PATHS["commercial"]] == ["auto", "human_only"]


def test_every_text_is_a_template_sent_with_consent_and_never_while_suppressed() -> None:
    fixed = [
        templates.SEND,
        templates.FOLLOW_1,
        templates.FOLLOW_3,
        templates.FOLLOW_7,
        templates.FOLLOW_14,
        templates.CONFIRM_TOTAL,
        templates.ACCEPTED,
        templates.FINANCING_DENIED,
    ]
    stems = [t.split("{")[0].replace("Hi", "").strip() for t in fixed]
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        seen = Scenario(spec).play()
        cfg = spec["ports"]
        for text in seen.world.texts:
            assert cfg.get("consent", {}).get(text["to"], cfg.get("default_consent", "ok")) == "ok", path.stem
            assert text["body"].startswith("Hi") and text["body"].endswith("Reply STOP to opt out."), path.stem
            assert any(s in text["body"] for s in stems), path.stem
            assert "c1" not in cfg.get("suppressed", []), path.stem


def test_dry_run_changes_nothing() -> None:
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        spec["events"] = [{**e, "dry_run": True} for e in spec["events"] if e["do"] == "start"]
        spec["expect"] = {}
        seen = Scenario(spec).play()
        fresh = World(spec["ports"], lambda: None).observe()
        assert {k: v for k, v in seen.world.observe().items() if k not in ("kpi", "kpi_events")} == {
            k: v for k, v in fresh.items() if k not in ("kpi", "kpi_events")
        }, path.stem


def test_start_is_idempotent_on_the_key() -> None:
    spec = json.loads(SCENARIOS[0].read_text())
    seen = Scenario({**spec, "events": [], "expect": {}}).play()
    body = EstimateBody(idempotency_key="k1", job_id="j1", customer_id="c1")
    first, second = start_estimate_flow(seen.engine, body, dry_run=True), start_estimate_flow(seen.engine, body, dry_run=True)
    assert first["id"] == second["id"] and first["workflow_key"] == KEY


def test_expiry_sweeper_expires_only_overdue_open_estimates() -> None:
    spec = json.loads(SCENARIOS[0].read_text())
    seen = Scenario({**spec, "expect": {}}).play()
    world = seen.world
    assert world.estimates["est1"]["status"] == "sent"
    from northcrest_workflows.estimate_and_pricing.workflow import EstimateAndPricing

    flow = EstimateAndPricing(world, world, world, world, world)
    assert flow.expire_due() == 0
    world.estimates["est1"]["valid_until"] = "2000-01-01T00:00:00+00:00"
    assert flow.expire_due() == 1 and flow.expire_due() == 0
