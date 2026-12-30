"""job_execution (W4): rules, the tech app contract, and invariants over every scenario.

The edge cases are the JSON scenarios in tests/scenarios/job_execution/.
"""

import json
from pathlib import Path

import pytest
from northcrest_workflows.engine.scenario import Scenario
from northcrest_workflows.job_execution import rules
from northcrest_workflows.job_execution.api import JobBody, start_job_flow
from northcrest_workflows.job_execution.fakes import World
from northcrest_workflows.job_execution.techapp import closeout_status, job_packet_view, validate_action
from northcrest_workflows.job_execution.workflow import HUMAN_ONLY_KINDS, PATHS, WORKFLOW

DIR = Path(__file__).parent / "scenarios" / "job_execution"
SCENARIOS = sorted(DIR.glob("*.json"))
EXPECTED_GATES = {"decline_gate", "part_gate", "callback_gate", "merge_gate", "change_gate", "permit_gate", "substitution_gate", "warranty_gate"}


def _spec(prefix: str) -> dict:
    return json.loads(next(p for p in SCENARIOS if p.name.startswith(prefix)).read_text())


def _complete_job() -> dict:
    world = World({"jobs": [json.loads(json.dumps(_spec("01_")["ports"]["jobs"][0]))]}, lambda: None)
    world.fill("j1")
    return world.job("j1")


def test_a_filled_job_has_nothing_missing() -> None:
    assert rules.missing_for_close(_complete_job()) == []


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"photos": {"after": ["r"], "data_plate": ["r"]}}, "photo:before"),
        ({"photos": {"before": ["r"], "data_plate": ["r"]}}, "photo:after"),
        ({"photos": {"before": ["r"], "after": ["r"]}}, "photo:data_plate"),
        ({"signatures": {}}, "signature:completion"),
        ({"hazard_open": True}, "hazard_open"),
        ({"permit_required": True}, "permit_not_approved"),
        ({"refrigerant_work": True}, "refrigerant_log"),
        ({"parts_expected": True, "parts_used": []}, "parts_not_recorded"),
    ],
)
def test_each_missing_thing_blocks_closing(change: dict, expected: str) -> None:
    assert expected in rules.missing_for_close({**_complete_job(), **change})


def test_every_checklist_item_is_required() -> None:
    job = _complete_job()
    for item in rules.checklist_for(job["trade"], job["job_type"]):
        broken = {**job, "checklist": {**job["checklist"], item: False}}
        assert f"checklist:{item}" in rules.missing_for_close(broken)


def test_checklist_depends_on_trade_and_job_type() -> None:
    assert rules.checklist_for("hvac", "tune_up") != rules.checklist_for("plumbing", "drain_cleaning") != rules.DEFAULT_CHECKLIST
    assert rules.checklist_for("roofing", "x") == rules.DEFAULT_CHECKLIST


def test_likely_parts_come_from_the_symptom() -> None:
    assert rules.likely_parts("There is NO HEAT") == ["igniter", "flame sensor", "control board"]
    assert rules.likely_parts("weird smell") == []


def test_customer_report_leaves_out_internal_notes() -> None:
    text = rules.summarize_notes([{"text": "Cleaned coils"}, {"text": "Gate code 1234", "internal": True}, {"text": "[internal] rude dog"}])
    assert text == "Here is what we did today: Cleaned coils." and "1234" not in text and "dog" not in text
    assert "technician will review" in rules.summarize_notes([])


def test_the_tech_app_contract_parses_and_rejects() -> None:
    base = {"id": "a1", "job_id": "j1", "client_ts": "2026-12-30T11:00:00Z"}
    assert validate_action("photo", {**base, "kind": "before", "ref": "r1"}).kind == "before"
    assert validate_action("part", {**base, "sku": "filter", "qty": 2}).qty == 2
    for kind, body in (
        ("nope", base),
        ("photo", {**base, "kind": "selfie", "ref": "r"}),
        ("signature", {**base, "kind": "x", "signer": "s", "ref": "r"}),
        ("part", {**base, "sku": "f", "qty": 0}),
    ):
        with pytest.raises(ValueError):
            validate_action(kind, body)


def test_closeout_status_tells_the_app_exactly_what_is_missing() -> None:
    job = {**_complete_job(), "photos": {}}
    status = closeout_status(job, rules.missing_for_close(job))
    assert status["can_close"] is False and "photo:before" in status["missing"] and json.dumps(status)


def test_the_packet_has_history_equipment_likely_parts_and_warranty_but_no_internal_notes() -> None:
    spec = _spec("01_")
    spec["ports"]["history"] = {"c1": [{"notes": [{"text": "Noisy blower"}, {"text": "Dog bites", "internal": True}]}]}
    spec["ports"]["warranty"] = {"e1": "active"}
    seen = Scenario(spec).play()
    run_id = next(iter(seen.store.runs))
    packet = seen.store.get_step(run_id, "packet")["output"]
    assert [n["text"] for n in packet["prior_notes"]] == ["Noisy blower"] and packet["warranty"] == "active"
    assert packet["equipment"][0]["serial"] == "S1" and packet["likely_parts"][0] == "igniter"
    stock = seen.store.get_step(run_id, "stock_check")["output"]
    assert stock["missing_parts"] == ["igniter"] and stock["pickup_suggestion"].startswith("Pick up before arrival")
    assert job_packet_view({**packet, **stock, "job_id": "j1"})["pickup_suggestion"]


def test_every_gate_is_in_the_definition_and_covered_by_a_scenario() -> None:
    gates = {s.key for s in WORKFLOW.steps if s.type == "approval_gate"}
    assert gates == EXPECTED_GATES
    covered = {a["step"] for p in SCENARIOS for a in json.loads(p.read_text())["expect"].get("approvals", [])}
    assert covered >= gates


def test_no_gate_lets_the_system_or_an_agent_approve() -> None:
    assert all(set(s.approvers) <= {"owner", "admin"} for s in WORKFLOW.steps if s.type == "approval_gate")


def test_human_only_kinds_have_no_automatic_step_and_write_nothing() -> None:
    steps = {s.key: s for s in WORKFLOW.steps}
    for kind in HUMAN_ONLY_KINDS:
        assert [steps[k].type for k in PATHS[kind]] == ["human_only"]
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        if path.name.startswith("17_") and spec["events"][0]["payload"]["kind"] in HUMAN_ONLY_KINDS:
            seen = Scenario(spec).play()
            fresh = World(spec["ports"], lambda: None).observe()
            assert {k: v for k, v in seen.world.observe().items() if k != "kpi_events" and k != "kpi"} == {
                k: v for k, v in fresh.items() if k not in ("kpi_events", "kpi")
            }, path.stem


def test_every_text_is_an_approved_draft_with_consent_and_never_while_disputed() -> None:
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        seen = Scenario(spec).play()
        cfg = spec["ports"]
        drafts = {e["payload"].get("followup_message") for e in spec["events"] if e["do"] == "start"}
        for text in seen.world.texts:
            assert cfg.get("consent", {}).get(text["to"], cfg.get("default_consent", "ok")) == "ok", path.stem
            assert text["body"] in drafts or text["body"].startswith("We are waiting on a part"), path.stem
            assert not seen.world.suppressed("c1"), path.stem  # no text went out while the customer was suppressed
        approved = {a["step_key"] for a in seen.store.approvals.values() if a["status"] == "approved"}
        if seen.world.texts:
            assert approved & {"decline_gate", "part_gate"}, path.stem


def test_dry_run_changes_nothing() -> None:
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        spec["events"] = [{**e, "dry_run": True} for e in spec["events"] if e["do"] == "start"]
        seen = Scenario(spec).play()
        after, fresh = seen.world.observe(), World(spec["ports"], lambda: None).observe()
        assert after == fresh, path.stem


def test_nothing_is_billed_while_billing_is_on_hold_or_disputed() -> None:
    for prefix in ("07d_", "08_", "12c_"):
        seen = Scenario(_spec(prefix)).play()
        assert seen.world.invoices == [], prefix


def test_api_entry_is_idempotent() -> None:
    seen = Scenario(_spec("02_"))
    body = JobBody(idempotency_key="k9", job_id="j1")
    first, again = start_job_flow(seen.engine, body), start_job_flow(seen.engine, body)
    assert first["id"] == again["id"] and len(seen.store.runs) == 1
