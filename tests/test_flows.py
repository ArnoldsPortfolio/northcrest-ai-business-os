"""Every compiled flow, every decision label, and the P0 journeys."""

import pytest
from northcrest_agents.catalog import F2, F4, F5, F7, F19, F22, F23, FLOWS
from northcrest_agents.routes import ROUTE_CASES, ROUTES
from northcrest_agents.supervisor import _GRAPHS, JourneyRunner
from northcrest_core.consent import GrantBook
from northcrest_governance.documents import FileDocumentCatalog
from northcrest_governance.memory import MemoryGovernanceStore
from northcrest_governance.service import GovernanceService


def test_every_flow_compiles_with_its_nodes() -> None:
    assert len(FLOWS) == 23
    for name, spec in FLOWS.items():
        graph = _GRAPHS[name]
        for node in spec.nodes:
            assert node in graph.nodes


@pytest.mark.parametrize("route_name", sorted(ROUTE_CASES))
def test_route_labels(route_name: str) -> None:
    for label, sample in ROUTE_CASES[route_name]:
        assert ROUTES[route_name](sample) == label


def test_catalog_routes_are_tested() -> None:
    used = {route for spec in FLOWS.values() for _node, route, _labels in spec.decisions}
    assert used <= set(ROUTES)
    assert used <= set(ROUTE_CASES)


def _with_sms(phone: str) -> JourneyRunner:
    book = GrantBook()
    book.record("sms", phone)
    service = GovernanceService(MemoryGovernanceStore(), FileDocumentCatalog(), records=book)
    return JourneyRunner(service)


def test_f2_emergency_keyword_escalates() -> None:
    state, _events = _with_sms("7025550100").run(
        {"problem_description": "I smell a gas leak", "tenant_id": "t", "phone": "7025550100", "channel": "sms"},
        start=F2,
        max_hops=1,
    )
    assert state["handoff_flow"] == F22
    assert state.get("emergency") is True


def test_f2_cold_after_three_nudges() -> None:
    state, _events = _with_sms("7025550100").run(
        {"no_reply": True, "lead_replied": False, "tenant_id": "t", "phone": "7025550100", "channel": "sms"},
        start=F2,
        max_hops=1,
    )
    assert state["workflow_status"] == "cold"
    assert int(state["touch_count"]) >= 3


def test_f4_tier_a_books_and_tier_c_nurtures() -> None:
    runner = JourneyRunner()
    hot, _events = runner.run(
        {
            "tenant_id": "t",
            "name": "Morgan Ellis",
            "phone": "7025550101",
            "postal_code": "89101",
            "timeline": "this_week",
            "budget_cents": 20000,
            "decision_maker": True,
        },
        start=F4,
        max_hops=1,
    )
    assert hot["tier"] == "A"
    assert hot["handoff_flow"] == F5
    cold, _events = runner.run(
        {"tenant_id": "t", "name": "A", "phone": "1", "postal_code": "89101", "timeline": "someday", "budget_cents": 0, "decision_maker": False},
        start=F4,
        max_hops=1,
    )
    assert cold["tier"] == "C"


def test_f4_out_of_area_stops() -> None:
    state, _events = JourneyRunner().run({"tenant_id": "t", "postal_code": "00000", "name": "A", "phone": "1"}, start=F4, max_hops=1)
    assert state["workflow_status"] == "disqualified"


def test_f5_conflict_releases_then_books() -> None:
    state, _events = JourneyRunner().run({"tenant_id": "t", "conflict_detected": True}, start=F5, max_hops=1)
    assert "release_hold_re_offer_slots" in state["trace"]
    assert state["handoff_flow"] == "f6_reminders_and_no_show"


def test_f7_server_prices_and_owner_gate() -> None:
    state, _events = JourneyRunner().run(
        {"tenant_id": "t", "proposed_lines": [{"sku": "AC-REPL", "qty": 1}], "owner_approves": True},
        start=F7,
        max_hops=1,
    )
    assert state["quote_total_cents"] == 680000
    assert state["over_threshold"] is True
    assert state["handoff_flow"] == "f8_quote_delivery_acceptance_deposit"


def test_f7_unknown_sku_is_repaired() -> None:
    state, _events = JourneyRunner().run(
        {"tenant_id": "t", "proposed_lines": [{"sku": "NOPE", "qty": 1}], "owner_approves": True},
        start=F7,
        max_hops=1,
    )
    assert "repair_once_else_flag_owner" in state["trace"]
    assert state["quote_total_cents"] == 8900


def test_f19_blocks_without_consent() -> None:
    state, _events = JourneyRunner().run({"tenant_id": "t"}, start=F19, max_hops=1)
    assert state["workflow_status"] == "blocked"


def test_f19_quiet_hours_defers() -> None:
    state, _events = JourneyRunner().run(
        {"tenant_id": "t", "flags": {"channel_consent": True, "inside_quiet_hours": True}},
        start=F19,
        max_hops=1,
    )
    assert state["workflow_status"] == "requeued"


def test_f22_stops_the_agents() -> None:
    state, _events = JourneyRunner().run({"tenant_id": "t"}, start=F22, max_hops=1)
    assert state["handoff_state"] == "human"
    assert state["workflow_status"] == "task_created"


def test_f23_dead_letters_after_retries() -> None:
    state, _events = JourneyRunner().run({"tenant_id": "t", "flags": {"retryable": True}}, start=F23, max_hops=1)
    assert state["workflow_status"] == "queued"
    assert int(state["retry_count"]) >= 3


def test_supervisor_records_one_event_per_hop() -> None:
    _state, events = _with_sms("7025550177").run(
        {
            "tenant_id": "t",
            "name": "Drew Patel",
            "phone": "7025550177",
            "channel": "sms",
            "problem_description": "Thermostat blank",
            "postal_code": "89117",
            "timeline": "this_week",
            "budget_cents": 22000,
            "decision_maker": True,
            "sms_consent": True,
            "lead_replied": True,
        }
    )
    flows = [event["flow"] for event in events]
    assert flows[0] == "f1_lead_capture_and_routing"
    assert "f4_qualification_and_scoring" in flows
    assert all(event["sector"] for event in events)
