"""F1 graph, the node contract, and DAG checks. No database and no network."""

import pytest
from northcrest_workflows.contract import WorkflowNode
from northcrest_workflows.dag import schemas_compatible, validate_graph
from northcrest_workflows.deadline import bind_deadline, reset_deadline
from northcrest_workflows.errors import LeadInvalid, NodeTimeout, WorkflowRejected
from northcrest_workflows.f1.memory import MemoryPorts
from northcrest_workflows.f1.node import build_f1_graph, project_f1
from northcrest_workflows.f1.schemas import F1Config
from northcrest_workflows.f1.spec import F1_NODE_IDS
from northcrest_workflows.graph_build import flag_route
from northcrest_workflows.registry import StubConfig, production_registry
from pydantic import BaseModel

_LEAD = {
    "source": "web form",
    "name": "Casey Nguyen",
    "contact": {"phone": "(702) 555-0188", "email": "Casey.Nguyen@example.com"},
    "message": "The AC is warm",
    "service_requested": "cooling",
    "campaign": "spring",
    "referral_code": "",
}


def _invoke(ports: MemoryPorts, extra: dict | None = None, config: dict | None = None) -> dict:
    payload = dict(_LEAD)
    payload.update(extra or {})
    payload["config"] = config or F1Config().model_dump()
    return build_f1_graph(ports).invoke({"data": payload, "trace": []})


def test_catalog_registers_every_flow_and_only_f1_runs() -> None:
    nodes = production_registry().all()
    assert [node.id for node in nodes] == [f"F{index}" for index in range(1, 24)]
    assert [node.id for node in nodes if node.runnable] == ["F1"]
    assert production_registry().get("F1").handoffs == ("F2", "F3", "F4")


def test_f1_graph_uses_the_diagram_node_ids() -> None:
    compiled = build_f1_graph(MemoryPorts())
    for node_id in F1_NODE_IDS:
        assert node_id in compiled.nodes


def test_new_web_lead_without_sms_consent_routes_to_email() -> None:
    ports = MemoryPorts()
    result = _invoke(ports)
    output = project_f1(result)
    assert result["trace"] == ["s", "n1", "n2", "d1", "d2", "n4", "d3", "d4", "n5", "f2b"]
    assert output.routing_decision.target == "F2"
    assert output.routing_decision.channel == "email"
    assert output.routing_decision.source_node == "f2b"
    assert output.lead_id
    assert output.score is not None
    assert output.pipeline_stage == "open"
    assert output.score_basis.startswith("placeholder:")
    assert ports.consent.email_only == ["7025550188"]
    assert ports.crm.leads[0]["email"] == "casey.nguyen@example.com"


def test_sms_consent_hands_off_to_f2_text() -> None:
    result = _invoke(MemoryPorts(sms={"7025550188": True}))
    assert result["trace"][-1] == "f2"
    assert result["data"]["routing_channel"] == "sms"
    assert "n5" not in result["trace"]


def test_explicit_live_call_hands_off_to_f3() -> None:
    result = _invoke(MemoryPorts(), {"live_call": True})
    assert result["data"]["handoff_target"] == "F3"
    assert result["trace"][-1] == "f3"


def test_call_source_counts_as_live_when_the_flag_is_omitted() -> None:
    result = _invoke(MemoryPorts(), {"source": "call", "live_call": None})
    assert result["data"]["handoff_target"] == "F3"


def test_duplicate_open_lead_merges_and_hands_off_to_f4() -> None:
    ports = MemoryPorts()
    ports.crm.leads.append(
        {
            "id": "lead-open",
            "contact_id": "contact-open",
            "status": "open",
            "phone": "7025550188",
            "email": "casey.nguyen@example.com",
            "external_id": "ext-1",
            "score": 42,
            "tier": "B",
            "assigned_owner_id": "owner-1",
        }
    )
    result = _invoke(ports)
    assert result["trace"] == ["s", "n1", "n2", "d1", "d2", "n3", "f4a"]
    assert result["data"]["handoff_target"] == "F4"
    assert result["data"]["handoff_reason"] == "re_score"
    assert result["data"]["lead_id"] == "lead-open"
    assert ports.crm.notes


def test_unknown_form_key_rejects_and_alerts() -> None:
    ports = MemoryPorts()
    result = _invoke(ports, {"form_key": "unknown"})
    assert result["trace"] == ["s", "n1", "n2", "d1", "x1", "e1"]
    assert result["data"]["terminal_status"] == "rejected"
    assert result["data"]["lead_id"] is None
    assert ports.notify.alerts == ["unknown_tenant"]
    assert ports.crm.leads == []


def test_missing_contact_fails_before_a_lead_is_stored() -> None:
    ports = MemoryPorts()
    with pytest.raises(LeadInvalid):
        _invoke(ports, {"contact": {"phone": "", "email": ""}})
    assert ports.crm.leads == []


def test_decision_route_only_reads_the_flag() -> None:
    assert flag_route("tenant_found")({"data": {"tenant_found": True}}) == "Yes"
    assert flag_route("tenant_found")({"data": {}}) == "No"


def test_zero_timeout_trips_the_cooperative_deadline() -> None:
    token = bind_deadline(0)
    try:
        with pytest.raises(NodeTimeout):
            _invoke(MemoryPorts())
    finally:
        reset_deadline(token)


def test_same_external_id_does_not_create_a_second_lead() -> None:
    ports = MemoryPorts()
    _invoke(ports, {"external_id": "ext-casey"})
    _invoke(ports, {"external_id": "ext-casey", "contact": {"phone": "7025550199", "email": "other@example.com"}})
    assert len(ports.crm.leads) == 1


def test_dag_rejects_a_cycle_a_schema_mismatch_and_a_stub() -> None:
    registry = production_registry()
    one = [{"instance_key": "a", "node_key": "F1", "config": {}}]
    validate_graph(one, [], registry, activating=True)
    two = [
        {"instance_key": "a", "node_key": "F1", "config": {}},
        {"instance_key": "b", "node_key": "F1", "config": {}},
    ]
    with pytest.raises(WorkflowRejected, match="does not satisfy"):
        validate_graph(two, [{"source_key": "a", "target_key": "b"}], registry, activating=False)
    validate_graph([{"instance_key": "a", "node_key": "F2", "config": {}}], [], registry, activating=False)
    with pytest.raises(WorkflowRejected, match="coming soon"):
        validate_graph([{"instance_key": "a", "node_key": "F2", "config": {}}], [], registry, activating=True)
    echo = _echo()
    from northcrest_workflows.registry import NodeRegistry

    local = NodeRegistry((echo,))
    cycle = [
        {"instance_key": "a", "node_key": "T", "config": {}},
        {"instance_key": "b", "node_key": "T", "config": {}},
    ]
    edges = [{"source_key": "a", "target_key": "b"}, {"source_key": "b", "target_key": "a"}]
    with pytest.raises(WorkflowRejected, match="cycle"):
        validate_graph(cycle, edges, local, activating=False)
    assert not schemas_compatible(registry.get("F1").output_model, registry.get("F1").input_model)


def _echo() -> WorkflowNode:
    class Box(BaseModel):
        value: str | None = None

    return WorkflowNode(
        id="T",
        name="Echo",
        version="1",
        department="Operations",
        summary="test",
        input_model=Box,
        output_model=Box,
        config_model=StubConfig,
        build_graph=lambda _ports: None,
        read_output=lambda _result: Box(),
        runnable=True,
    )
