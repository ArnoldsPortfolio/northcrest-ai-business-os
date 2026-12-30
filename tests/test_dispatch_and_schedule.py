"""dispatch_and_schedule (W3): scoring, seeded scheduler runs, invariants over every scenario, sweepers, board DTO.

The edge cases are the JSON scenarios in tests/scenarios/dispatch_and_schedule/.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from northcrest_workflows.dispatch_and_schedule import scoring, templates
from northcrest_workflows.dispatch_and_schedule.api import DispatchBody, start_dispatch
from northcrest_workflows.dispatch_and_schedule.dto import board_view
from northcrest_workflows.dispatch_and_schedule.fakes import seeded_day
from northcrest_workflows.dispatch_and_schedule.workflow import WORKFLOW, DispatchAndSchedule
from northcrest_workflows.engine.scenario import Scenario

DIR = Path(__file__).parent / "scenarios" / "dispatch_and_schedule"
SCENARIOS = sorted(DIR.glob("*.json"))
EXPECTED_GATES = {"surge_gate", "displace_gate", "overtime_gate", "callout_gate", "overrun_gate", "trip_fee_gate"}
SEEDS = range(40)


def _spec(prefix: str) -> dict:
    return json.loads(next(p for p in SCENARIOS if p.name.startswith(prefix)).read_text())


def _plan(seed: int) -> dict:
    crew, jobs = seeded_day(seed)
    return scoring.plan(jobs, crew)


def test_same_seed_gives_the_same_plan_every_time() -> None:
    for seed in SEEDS:
        assert _plan(seed) == _plan(seed)


def test_different_seeds_give_different_days() -> None:
    assert seeded_day(1) != seeded_day(2) and seeded_day(1) == seeded_day(1)


def test_no_seeded_plan_double_books_or_uses_an_unqualified_tech() -> None:
    for seed in SEEDS:
        crew, jobs = seeded_day(seed)
        result = scoring.plan(jobs, crew)
        by_job, by_id = {j["id"]: j for j in jobs}, {t["id"]: t for t in crew}
        per_tech: dict[str, list[dict]] = {}
        for job_id, tech_id in result["placed"].items():
            job, tech = by_job[job_id], by_id[tech_id]
            assert tech["skills"] and job["skill"] in tech["skills"] and job["zone"] in tech["zones"], (seed, job_id)
            assert tech["level"] != "trainee" or job["trainee_ok"], (seed, job_id)  # trainees only on trainee-ok work
            per_tech.setdefault(tech_id, []).append(job)
        for items in per_tech.values():
            assert not any(scoring.overlaps(a, b) for i, a in enumerate(items) for b in items[i + 1 :]), seed
        assert set(result["placed"]) | set(result["unplaced"]) == set(by_job) and not set(result["placed"]) & set(result["unplaced"])


def test_higher_priority_jobs_are_placed_first_when_capacity_is_short() -> None:
    crew, jobs = seeded_day(5, techs=2, jobs=30)
    result = scoring.plan(jobs, crew)
    order = scoring.PRIORITY_ORDER
    placed = [order[j["priority"]] for j in jobs if j["id"] in result["placed"]]
    unplaced = [order[j["priority"]] for j in jobs if j["id"] in result["unplaced"]]
    assert unplaced and placed and min(unplaced) >= min(placed)


def test_ties_break_on_technician_id() -> None:
    tech = lambda i: {"id": i, "skills": ["hvac"], "zones": ["c"], "zone": "c", "level": "tech", "on_shift": True, "jobs": []}  # noqa: E731
    job = {"id": "j", "skill": "hvac", "zone": "c", "start": "2027-01-05T09:00:00Z", "end": "2027-01-05T10:00:00Z", "priority": "P3"}
    ranked, _ = scoring.rank(job, [tech("b"), tech("a"), tech("c")])
    assert [c["tech_id"] for c in ranked] == ["a", "b", "c"]


@pytest.mark.parametrize("reason", ["off_shift", "skill", "license", "zone", "equipment", "declined", "trainee_unsupervised", "busy"])
def test_every_hard_rule_can_reject(reason: str) -> None:
    tech = {"id": "t1", "skills": ["hvac"], "licenses": [], "zones": ["c"], "zone": "c", "level": "tech", "on_shift": True, "jobs": [], "equipment": []}
    job = {"id": "j", "skill": "hvac", "license": "", "zone": "c", "start": "2027-01-05T09:00:00Z", "end": "2027-01-05T10:00:00Z", "priority": "P3"}
    exclude: list = []
    match reason:
        case "off_shift":
            tech["on_shift"] = False
        case "skill":
            job["skill"] = "plumbing"
        case "license":
            job["license"] = "gas"
        case "zone":
            job["zone"] = "elsewhere"
        case "equipment":
            job["requires_equipment"] = "scope"
        case "declined":
            exclude = ["t1"]
        case "trainee_unsupervised":
            tech["level"] = "trainee"
        case "busy":
            tech["jobs"] = [{"id": "o", "start": job["start"], "end": job["end"], "priority": "P3"}]
    assert scoring.reject_reason(job, tech, {"t1": tech}, exclude) == reason


def test_every_gate_is_in_the_definition_and_covered_by_a_scenario() -> None:
    gates = {s.key for s in WORKFLOW.steps if s.type == "approval_gate"}
    assert gates == EXPECTED_GATES
    covered = {a["step"] for p in SCENARIOS for a in json.loads(p.read_text())["expect"].get("approvals", [])}
    assert covered >= gates


def test_no_gate_lets_the_system_or_an_agent_approve() -> None:
    assert all(set(s.approvers) <= {"owner", "admin"} for s in WORKFLOW.steps if s.type == "approval_gate")


def test_texts_are_fixed_templates_with_consent_and_never_say_please_or_price() -> None:
    allowed = [t.split("{")[0] for t in (templates.ETA, templates.LATE, templates.MOVED, templates.NOT_HOME)]
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        seen = Scenario(spec).play()
        cfg = spec["ports"]
        for text in seen.world.texts:
            assert cfg.get("consent", {}).get(text["to"], cfg.get("default_consent", "ok")) == "ok", path.stem
            assert any(text["body"].startswith(a) for a in allowed) and "please" not in text["body"].lower() and "$" not in text["body"], path.stem


def test_dry_run_changes_nothing() -> None:
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        spec["events"] = [{**e, "dry_run": True} for e in spec["events"] if e["do"] == "start"]
        seen = Scenario(spec).play()
        base = json.loads(path.read_text())["ports"]
        assert not (seen.world.texts or seen.world.pages or seen.world.fees), path.stem
        assert seen.world.observe()["assignments"] == {j["id"]: j.get("techs") or [] for j in base.get("jobs", []) if j.get("tech")}, path.stem


def test_late_sweeper_starts_one_run_per_late_job_and_skips_checked_in_or_on_time_jobs() -> None:
    seen = Scenario(_spec("15_"))
    seen.world.job_rows["j2"] = {**seen.world.job_rows["j1"], "id": "j2", "start": "2027-01-05T09:00:00Z", "end": "2027-01-05T10:00:00Z", "checked_in": True}
    seen.world.job_rows["j3"] = {**seen.world.job_rows["j1"], "id": "j3", "start": "2027-01-05T20:00:00Z", "end": "2027-01-05T21:00:00Z"}
    flow = DispatchAndSchedule(*[seen.world] * 8)
    seen.clock.at = datetime(2027, 1, 5, 15, 20, tzinfo=timezone.utc)
    assert flow.detect_lateness(seen.engine) == 1  # only j1: j2 checked in, j3 not due yet
    flow.detect_lateness(seen.engine)  # a second sweep must not start another run
    assert len([r for r in seen.store.runs.values() if r["workflow_key"] == "dispatch_and_schedule"]) == 1
    assert len(seen.world.texts) == 1


def test_end_of_day_run_is_once_per_day() -> None:
    seen = Scenario(_spec("16b_"))
    flow = DispatchAndSchedule(*[seen.world] * 8)
    first, again = flow.end_of_day(seen.engine, "2027-01-05"), flow.end_of_day(seen.engine, "2027-01-05")
    assert first["id"] == again["id"]


def test_board_view_is_ui_ready() -> None:
    seen = Scenario(_spec("15_"))
    now = datetime(2027, 1, 5, 15, 30, tzinfo=timezone.utc)
    seen.world.job_rows["q"] = {**seen.world.job_rows["j1"], "id": "q", "tech": None, "techs": [], "priority": "P1"}
    view = board_view(seen.world.techs(""), [seen.world.job("j1"), seen.world.job("q")], now)
    assert [lane["tech_id"] for lane in view["lanes"]] == ["t1", "t2", "t3"]
    assert {"kind": "late", "job_id": "j1"} in view["alerts"] and {"kind": "unassigned_urgent", "job_id": "q"} in view["alerts"]
    assert view["queue"][0]["id"] == "q" and view["lanes"][0]["jobs"][0]["id"] == "j1" and json.dumps(view)


def test_a_surge_is_visible_on_the_board() -> None:
    spec = _spec("04_")
    seen = Scenario(spec)
    jobs = [seen.world.job(j) for j in seen.world.job_rows]
    assert board_view(seen.world.techs(""), jobs, datetime(2027, 1, 5, 8, tzinfo=timezone.utc))["surge"] is True


def test_api_entry_is_idempotent() -> None:
    seen = Scenario(_spec("01_"))
    body = DispatchBody(idempotency_key="k1", job_id="j1", day="2027-01-05")
    first, again = start_dispatch(seen.engine, body), start_dispatch(seen.engine, body)
    assert first["id"] == again["id"] and len(seen.store.runs) == 1
