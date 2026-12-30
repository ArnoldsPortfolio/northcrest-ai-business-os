"""Audit over all eight domain workflows: gates, consent, self-approval and dry-run.

Every check runs over every scenario file in tests/scenarios/<workflow>/, so a new scenario is audited the day it is added.
"""

import importlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from northcrest_workflows.engine.scenario import LIBRARY, Scenario, _library
from northcrest_workflows.errors import WorkflowForbidden
from northcrest_workflows.lead_response import ports as lead_ports

SC = Path(__file__).parent / "scenarios"
CUSTOMER_FACING = tuple(name for name in LIBRARY if name != "cash_inventory_compliance")
NOT_PEOPLE = ("agent", "system", "workflow", "bot", "ai")
APPROVER_ROLES = {"owner", "admin"}


def specs(name: str) -> list[tuple[Path, dict]]:
    return [(p, json.loads(p.read_text())) for p in sorted((SC / name).glob("*.json"))]


ALL = [(name, p, spec) for name in LIBRARY for p, spec in specs(name)]
IDS = [f"{name}/{p.stem}" for name, p, _ in ALL]


def definition(name: str):
    return importlib.import_module(f"northcrest_workflows.{name}.workflow").WORKFLOW


def gates(name: str) -> dict:
    return {s.key: s for s in definition(name).steps if s.type == "approval_gate"}


# --- 1. every gate exists in code and is covered by a test --------------------------------------------------------------------------------


@pytest.mark.parametrize("name", LIBRARY)
def test_every_gate_is_covered_by_a_scenario_that_asserts_its_approval(name: str) -> None:
    covered = {a["step"] for _, spec in specs(name) for a in spec["expect"].get("approvals", [])}
    assert gates(name), f"{name} has no approval gates"
    assert not set(gates(name)) - covered, f"{name}: gates never asserted by a scenario: {sorted(set(gates(name)) - covered)}"


@pytest.mark.parametrize("name", LIBRARY)
def test_every_gate_is_decided_by_owner_or_admin_only(name: str) -> None:
    for key, step in gates(name).items():
        assert step.approvers and set(step.approvers) <= APPROVER_ROLES, (name, key, step.approvers)
        assert step.timeout_seconds > 0, f"{name}.{key} must expire, and an expired approval counts as rejected"


@pytest.mark.parametrize("name", LIBRARY)
def test_every_scenario_that_expects_a_gate_names_a_real_gate(name: str) -> None:
    for path, spec in specs(name):
        for approval in spec["expect"].get("approvals", []):
            assert approval["step"] in gates(name), (path.stem, approval["step"])


# --- 2. no outbound customer message without a consent check ------------------------------------------------------------------------------


def _source(name: str, files: tuple[str, ...] = ("workflow.py",)) -> str:
    """The workflow's own handlers. The provider adapter sits behind the consent wrapper and is checked by the scenario tests below."""
    return "\n".join((Path(lead_ports.__file__).parents[1] / name / f).read_text() for f in files)


@pytest.mark.parametrize("name", CUSTOMER_FACING)
def test_texts_are_only_sent_through_the_consent_wrapper(name: str) -> None:
    source = _source(name)
    assert "ConsentedTexts(" in source, name
    sends = [line.strip() for line in source.splitlines() if ".send(" in line and "def " not in line]
    assert sends and all("self._sender.send(" in line for line in sends), (name, sends)


def test_the_cash_workflow_has_no_way_to_send_a_customer_a_message() -> None:
    source = _source("cash_inventory_compliance")
    assert ".send(" not in source and "ConsentedTexts" not in source


class _NoConsent:
    def status(self, to: str) -> str:
        return "none"

    def __getattr__(self, attr):
        return lambda *a, **k: "none"


@pytest.mark.parametrize(("name", "path", "spec"), ALL, ids=IDS)
def test_every_text_in_every_scenario_went_through_the_consent_check(name: str, path: Path, spec: dict, monkeypatch) -> None:
    asked: list[tuple[str, str]] = []
    original = lead_ports.ConsentedTexts.send

    def spy(self, to: str, body: str, key: str) -> dict:
        asked.append((to, body))
        return original(self, to, body, key)

    monkeypatch.setattr(lead_ports.ConsentedTexts, "send", spy)
    world = Scenario(spec).play().world
    for text in world.observe().get("texts", []):
        assert (text["to"], text["body"]) in asked, f"{name}/{path.stem}: a text reached the provider without the consent wrapper"


@pytest.mark.parametrize(("name", "path", "spec"), ALL, ids=IDS)
def test_with_consent_withdrawn_no_scenario_sends_any_text(name: str, path: Path, spec: dict, monkeypatch) -> None:
    original_init = lead_ports.ConsentedTexts.__init__
    monkeypatch.setattr(lead_ports.ConsentedTexts, "__init__", lambda self, consent, provider: original_init(self, _NoConsent(), provider))
    world = Scenario(spec).play().world
    assert world.observe().get("texts", []) == [], f"{name}/{path.stem} texted a customer who has not consented"


# --- 3. no agent can approve its own action -----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("name", "path", "spec"), ALL, ids=IDS)
def test_nothing_is_approved_unless_a_person_event_approved_it(name: str, path: Path, spec: dict) -> None:
    played = Scenario(spec).play()
    approved = [a["step_key"] for a in played.store.approvals.values() if a["status"] == "approved"]
    by_people = [e["step"] for e in spec["events"] if e["do"] == "approve"]
    assert set(approved) <= set(by_people), f"{name}/{path.stem}: approved without a person: {approved} vs {by_people}"
    assert all(a["decided_by"] for a in played.store.approvals.values() if a["status"] == "approved")


@pytest.mark.parametrize(("name", "path", "spec"), ALL, ids=IDS)
def test_an_agent_or_system_role_cannot_answer_any_open_approval(name: str, path: Path, spec: dict) -> None:
    played = Scenario(spec).play()
    for approval in [a for a in played.store.approvals.values() if a["status"] == "pending"]:
        for role in NOT_PEOPLE:
            with pytest.raises(WorkflowForbidden):
                played.engine.decide(approval["id"], True, "agent-1", role)
        assert played.store.approvals[approval["id"]]["status"] == "pending"


# --- 4. dry-run sends nothing and changes nothing ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("name", "path", "spec"), ALL, ids=IDS)
def test_dry_run_changes_nothing_in_the_outside_world(name: str, path: Path, spec: dict) -> None:
    dry = {**spec, "events": [{**e, "dry_run": True} for e in spec["events"] if e["do"] == "start"], "expect": {}}
    played = Scenario(dry).play()
    fresh = _library(name, spec.get("ports", {}), lambda: datetime(2026, 12, 30, tzinfo=UTC))[3].observe()
    skip = ("kpi", "kpi_events")
    seen = {k: v for k, v in played.world.observe().items() if k not in skip}
    assert seen == {k: v for k, v in fresh.items() if k not in skip}, f"{name}/{path.stem} changed the world in dry-run"
