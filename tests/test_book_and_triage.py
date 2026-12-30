"""book_and_triage (W2): rules, invariants over every scenario, the reminder sweeper and the slot lock.

The edge cases are the JSON scenarios in tests/scenarios/book_and_triage/.
"""

import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from northcrest_workflows.book_and_triage import rules, templates
from northcrest_workflows.book_and_triage.api import IntakeBody, start_booking
from northcrest_workflows.book_and_triage.dto import booking_card, reschedule_proposal
from northcrest_workflows.book_and_triage.fakes import World
from northcrest_workflows.book_and_triage.workflow import WORKFLOW, BookAndTriage
from northcrest_workflows.engine.scenario import Scenario

DIR = Path(__file__).parent / "scenarios" / "book_and_triage"
SCENARIOS = sorted(DIR.glob("*.json"))
EXPECTED_GATES = {"surcharge_gate", "bump_gate", "fee_gate", "scope_gate", "permit_gate", "booking_gate", "cancel_fee_gate", "batch_gate"}


def _spec(name: str) -> dict:
    return json.loads(next(p for p in SCENARIOS if p.name.startswith(name)).read_text())


@pytest.mark.parametrize(
    ("service", "text", "want"),
    [
        ("tune_up", "annual tune up", "P4"),
        ("leak_repair", "slow leak under sink", "P3"),
        ("furnace_repair", "we have no heat", "P2"),
        ("ac_repair", "no ac and it is 100 degrees", "P2"),
        ("furnace_repair", "I smell gas", "P1"),
        ("panel_upgrade", "sparks from the panel", "P1"),
        ("drain_cleaning", "flooding in the basement", "P1"),
    ],
)
def test_priority(service: str, text: str, want: str) -> None:
    assert rules.priority(service, text) == want


def test_only_whitelisted_p3_p4_with_no_flags_book_without_a_person() -> None:
    cases = [
        ("tune_up", {}, True),
        ("tune_up", {"commercial": True}, False),
        ("tune_up", {"requester_role": "tenant"}, False),
        ("tune_up", {"preferred_tech": "t2"}, False),
    ]
    cases += [("tune_up", {"message": "no heat"}, False), ("leak_repair", {}, False), ("gas_line", {}, False), ("tune_up", {"minor_only_on_site": True}, False)]
    for service, extra, auto in cases:
        spec = _spec("01_whitelisted")
        spec["events"][0]["payload"].update({"service": service, **extra})
        seen = Scenario(spec).play()
        assert (not seen.store.approvals and not seen.tasks.created) == auto, (service, extra)


def test_every_gate_is_in_the_definition_and_covered_by_a_scenario() -> None:
    gates = {s.key for s in WORKFLOW.steps if s.type == "approval_gate"}
    assert gates == EXPECTED_GATES
    covered = {a["step"] for p in SCENARIOS for a in json.loads(p.read_text())["expect"].get("approvals", [])}
    assert covered >= gates


def test_no_gate_lets_the_system_or_an_agent_approve() -> None:
    for step in WORKFLOW.steps:
        if step.type == "approval_gate":
            assert set(step.approvers) <= {"owner", "admin"}


def test_no_text_in_any_scenario_goes_out_without_consent_or_outside_the_templates() -> None:
    allowed = (templates.CONFIRM, templates.REMIND_48, templates.REMIND_2, templates.RELEASED)
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        seen = Scenario(spec).play()
        cfg = spec.get("ports", {})
        for text in seen.world.texts:
            assert cfg.get("consent", {}).get("5550100200", cfg.get("default_consent", "ok")) == "ok", path.stem
            assert "$" not in text["body"] and any(text["body"].startswith(t.split("{")[0].strip()) for t in allowed), path.stem


def test_dry_run_changes_nothing_in_the_world() -> None:
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        spec["events"] = [{**e, "dry_run": True} for e in spec["events"] if e["do"] == "start"]
        seen = Scenario(spec).play()
        w = seen.world
        assert not (w.texts or w.pages or w.holds or w.booked or w.fees or w.moved or w.queue or w.payer_records), path.stem


def test_a_slot_can_be_held_by_only_one_run_even_under_a_race() -> None:
    clock = lambda: datetime(2026, 12, 30, 12, tzinfo=timezone.utc)  # noqa: E731
    world = World({"slots": [{"id": "s1", "tech": "t1", "start": "2027-01-05T15:00:00Z"}]}, clock)
    wins: list[str] = []
    gate = threading.Barrier(8)

    def grab(run: str) -> None:
        gate.wait()
        if world.hold("s1", run, clock() + timedelta(hours=1)):
            wins.append(run)

    threads = [threading.Thread(target=grab, args=(f"r{i}",)) for i in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(wins) == 1


def _booked_world() -> tuple[Scenario, BookAndTriage]:
    seen = Scenario(_spec("01_whitelisted")).play()
    w = seen.world
    return seen, BookAndTriage(w, w, w, w, w, w, w, w, w, w)


def test_reminders_go_out_when_due_once_each_and_only_if_still_booked() -> None:
    seen, flow = _booked_world()
    assert flow.send_due_reminders() == 0
    seen.clock.at = datetime(2027, 1, 3, 15, 1, tzinfo=timezone.utc)  # 48h before the visit
    assert flow.send_due_reminders() == 1 and flow.send_due_reminders() == 0
    seen.clock.at = datetime(2027, 1, 5, 13, 1, tzinfo=timezone.utc)  # 2h before
    seen.world.cancelled.add("s1")  # the customer cancelled
    assert flow.send_due_reminders() == 0
    assert [t["body"] for t in seen.world.texts][-1].startswith("Hi Sam, a reminder: your visit is in 2 days")


def test_reminders_respect_consent() -> None:
    seen, flow = _booked_world()
    seen.world.cfg["default_consent"] = "stop"
    seen.clock.at = datetime(2027, 1, 3, 15, 1, tzinfo=timezone.utc)
    before = len(seen.world.texts)
    assert flow.send_due_reminders() == 0 and len(seen.world.texts) == before


def test_booking_card_is_ui_ready() -> None:
    seen = Scenario(_spec("03_p2")).play()
    run = next(iter(seen.store.runs.values()))
    steps = {k: seen.store.get_step(run["id"], k) for k in [s.key for s in WORKFLOW.steps]}
    card = booking_card(run, steps, list(seen.store.approvals.values()), seen.tasks.created)
    assert card["priority"] == "P2" and card["status_label"] == "Waiting" and card["customer"]["name"] == "Sam Ortiz"
    assert card["waiting_on"][0]["kind"] == "approval" and card["waiting_on"][0]["step"] == "booking_gate" and card["slot"]["id"] == "s1"
    assert json.dumps(card)  # plain data only


def test_reschedule_proposal_is_one_list() -> None:
    assert reschedule_proposal([{"job_id": "j1", "from": "a", "to": "b", "extra": 1}]) == {"count": 1, "moves": [{"job_id": "j1", "from": "a", "to": "b"}]}


def test_api_entry_uses_the_idempotency_key_so_a_double_submit_is_one_run() -> None:
    seen = Scenario(_spec("01_whitelisted"))
    body = IntakeBody(
        idempotency_key="k1", name="Sam Ortiz", phone="5550100200", address="44 Pine Street", postal_code="97201", service="tune_up", confirmed=True
    )
    first = start_booking(seen.engine, body)
    again = start_booking(seen.engine, body)
    assert first["id"] == again["id"] and len(seen.store.runs) == 1
