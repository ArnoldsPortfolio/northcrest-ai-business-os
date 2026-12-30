"""lead_response (W1): rules, the invariants every scenario must keep, and the thin adapters.

The edge cases are the JSON scenarios in tests/scenarios/lead_response/.
"""

import json
from pathlib import Path

import pytest
from northcrest_workflows.engine.scenario import Scenario
from northcrest_workflows.lead_response import rules, templates
from northcrest_workflows.lead_response.adapters import ProviderTexts, RepoConsent
from northcrest_workflows.lead_response.kpis import summarize
from northcrest_workflows.lead_response.ports import ConsentedTexts
from northcrest_workflows.lead_response.workflow import WORKFLOW, address_key

SCENARIOS = sorted((Path(__file__).parent / "scenarios" / "lead_response").glob("*.json"))
TEMPLATE_BODIES = {
    templates.EMERGENCY,
    templates.DECLINE,
    templates.fill(templates.TEXT_BACK, "Pat"),
    templates.fill(templates.AFTER_HOURS, "Pat"),
    templates.fill(templates.DECLINE_REFERRAL, partners="Acme Cooling"),
}


@pytest.mark.parametrize(
    "text",
    [
        "I smell gas",
        "there is a gas smell",
        "smells like gas in the kitchen",
        "gas leak!",
        "carbon monoxide detector is beeping",
        "we have a burst pipe",
        "the pipe burst",
        "sparks coming from the panel",
        "sparking outlet",
        "flooding in the basement",
        "sewage backup in the tub",
        "no heat and we have an elderly parent here",
        "the furnace is out and the baby is cold",
    ],
)
def test_emergency_phrases_are_caught_by_rules(text: str) -> None:
    assert rules.classify(text).intent == "emergency" and rules.classify(text).priority == "P1"


@pytest.mark.parametrize("text", ["my ac needs a tune up", "no heat in the garage workshop", "can I get a quote for a new water heater", "gas bill question"])
def test_ordinary_requests_are_not_emergencies(text: str) -> None:
    assert rules.classify(text).intent != "emergency"


def test_rules_come_first_and_the_model_is_second_and_cannot_remove_an_emergency():
    asked: list[str] = []
    assert rules.classify("I need a quote for a new furnace", llm=lambda t: asked.append(t)).intent == "quote" and asked == []
    assert rules.classify("hmm odd", llm=lambda t: {"intent": "complaint"}).intent == "complaint"
    assert rules.classify("hmm odd", llm=lambda t: {"intent": "made_up"}).intent == "other"
    assert rules.classify("hmm odd", llm=lambda t: 1 / 0).intent == "other"
    assert rules.classify("I smell gas", llm=lambda t: {"intent": "service", "emergency": False}).intent == "emergency"
    assert rules.classify("hmm odd", llm=lambda t: {"intent": "service", "emergency": True}).intent == "emergency"


def test_sla_gets_shorter_as_priority_rises():
    assert [rules.SLA_SECONDS[p] for p in ("P1", "P2", "P3", "P4")] == sorted(rules.SLA_SECONDS.values())


def test_the_same_address_written_two_ways_matches():
    assert address_key("12 Oak Street, Apt. 4") == address_key("12 oak st apt 4")


def test_every_workflow_text_is_fixed_wording_or_an_approved_draft_and_never_mentions_money_or_arrival():
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        seen = Scenario(spec).play()
        drafts = {e["payload"].get("draft_message") for e in spec["events"] if e["do"] == "start"}
        for text in seen.world.texts:
            assert text["body"] in TEMPLATE_BODIES or text["body"] in drafts, f"{path.stem}: {text['body']!r}"
            if text["body"] in TEMPLATE_BODIES:
                assert not any(word in text["body"].lower() for word in ("$", "balance", "owe", "arrive", "warranty", "covered")), path.stem


def test_no_text_goes_out_in_any_scenario_without_a_consent_check_passing():
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        seen = Scenario(spec).play()
        cfg = spec.get("ports", {})
        for text in seen.world.texts:
            assert cfg.get("consent", {}).get(text["to"], cfg.get("default_consent", "ok")) == "ok", path.stem


def test_a_draft_text_is_sent_only_after_its_gate_is_approved():
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        if not any(e["payload"].get("draft_message") for e in spec["events"] if e["do"] == "start"):
            continue
        run = Scenario(spec).play()
        approved = any(a["status"] == "approved" for a in run.store.approvals.values() if a["step_key"] == "draft_gate")
        sent = any(t["body"] == spec["events"][0]["payload"]["draft_message"] for t in run.world.texts)
        assert sent == approved, path.stem


def test_nobody_but_a_person_can_approve_and_the_workflow_never_approves_for_itself():
    names = {step.key: step for step in WORKFLOW.steps}
    gates = [s for s in WORKFLOW.steps if s.type == "approval_gate"]
    assert {g.key for g in gates} == {"block_gate", "referral_gate", "draft_gate"}
    assert all("system" not in g.approvers and "agent" not in g.approvers for g in gates)
    assert names["emergency_task"].type == "human_only" and names["emergency_text"].type == "notify"


def test_opted_out_callers_task_says_phone_callback_only():
    spec = json.loads((SCENARIOS[0].parent / "04_opted_out_phone_callback_only.json").read_text())
    run = Scenario(spec).play()
    assert run.tasks.created[0]["context"]["contact_mode"] == "phone_callback_only"
    assert run.tasks.created[0]["context"]["triage"]["priority"] == "P3"


def test_the_emergency_task_carries_the_full_context_for_the_human():
    spec = json.loads((SCENARIOS[0].parent / "03_emergency_gas_never_auto_advice.json").read_text())
    ctx = Scenario(spec).play().tasks.created[0]["context"]
    assert ctx["customer"]["name"] == "Pat Lee" and "gas smell" in ctx["message"] and ctx["triage"]["intent"] == "emergency"


def test_a_closed_spam_lead_can_be_restored_by_a_person():
    spec = json.loads((SCENARIOS[0].parent / "06_spam_auto_closed_and_audited.json").read_text())
    run = Scenario(spec).play()
    assert run.world.closed == ["spam"]
    from northcrest_workflows.lead_response.workflow import LeadResponse

    lead_id = next(iter(run.world.leads))
    LeadResponse(run.world, run.world, run.world, run.world, run.world, run.world, run.world, run.world).restore(lead_id, "u1")
    assert "closed" not in run.world.leads[lead_id] and run.world.restored == [lead_id]
    assert any(e["name"] == "lead_restored" and e["by"] == "u1" for e in run.world.kpi)


def test_every_path_logs_the_lead_source_for_attribution():
    for path in SCENARIOS:
        spec = json.loads(path.read_text())
        if spec["events"][0]["do"] != "start" or spec["events"][0].get("dry_run"):
            continue
        seen = Scenario(spec).play()
        assert any(e["name"] == "lead_source" and e["source"] == "google_ads" for e in seen.world.kpi), path.stem


def test_kpis_from_events():
    events = [
        {"name": "call_answered"},
        {"name": "call_missed"},
        {"name": "call_missed"},
        {"name": "missed_call_recovered"},
        {"name": "first_response", "seconds": 20},
        {"name": "first_response", "seconds": 40},
        {"name": "lead_source", "lead_id": "a"},
        {"name": "lead_source", "lead_id": "b"},
        {"name": "lead_booked", "lead_id": "a"},
    ]
    assert summarize(events) == {"answer_rate": 0.3333, "missed_call_recovery_rate": 0.5, "avg_first_response_seconds": 30.0, "lead_to_booked_rate": 0.5}
    assert summarize([]) == {"answer_rate": None, "missed_call_recovery_rate": None, "avg_first_response_seconds": None, "lead_to_booked_rate": None}


class _Repo:
    def __init__(self, ok: bool | None) -> None:
        self.ok = ok

    def latest(self, channel: str, address: str) -> bool | None:
        return self.ok if channel == "sms" else None


class _Provider:
    def __init__(self) -> None:
        self.sent: list[tuple] = []

    def send(self, to, body, from_number):
        self.sent.append((to, body, from_number))
        return {"sid": "x"}


def test_the_consent_adapter_and_provider_adapter_work_together_and_block_without_a_grant():
    provider = _Provider()
    allowed = ConsentedTexts(RepoConsent(_Repo(True)), ProviderTexts(provider, "5559990000"))
    blocked = ConsentedTexts(RepoConsent(_Repo(None)), ProviderTexts(provider, "5559990000"))
    stopped = ConsentedTexts(RepoConsent(_Repo(False)), ProviderTexts(provider, "5559990000"))
    assert allowed.send("5550100100", "hi", "k")["sent"] is True and provider.sent == [("5550100100", "hi", "5559990000")]
    assert blocked.send("5550100100", "hi", "k") == {"sent": False, "reason": "no_consent"} and len(provider.sent) == 1
    assert stopped.send("5550100100", "hi", "k") == {"sent": False, "reason": "opted_out"} and len(provider.sent) == 1
