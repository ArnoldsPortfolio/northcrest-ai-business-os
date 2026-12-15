"""The stored spec and the code export are the same document."""

import pytest
from northcrest_workflows.errors import WorkflowRejected
from northcrest_workflows.f1.spec import F1_STEPS
from northcrest_workflows.spec import NodePolicy, WorkflowSpecAdapter, content_hash, diff_specs, guard_replacement, load_seeded_spec, parse_spec
from pydantic import ValidationError


def test_seeded_specs_match_the_code_export() -> None:
    adapter = WorkflowSpecAdapter()
    for key in ("f1_lead_capture", "f2_speed_to_lead"):
        exported = adapter.export_code(key)
        seeded, digest = load_seeded_spec(key)
        assert seeded.model_dump(mode="json") == exported.model_dump(mode="json")
        assert digest == content_hash(exported)
        assert digest == content_hash(seeded)


def test_f1_spec_loads_back_into_the_engine_steps() -> None:
    adapter = WorkflowSpecAdapter()
    assert adapter.load_steps(adapter.export_code("f1_lead_capture")) == F1_STEPS


def test_speed_to_lead_template_sends_itself_and_a_model_reply_asks() -> None:
    spec = WorkflowSpecAdapter().export_code("f2_speed_to_lead")
    nodes = {node.id: node for node in spec.nodes}
    template = nodes["a4"].policy
    assert template.autonomy == "auto"
    assert template.sends == "template"
    assert template.after_node == "d2"
    assert template.after_result == "clear"
    reply = nodes["a3"].policy
    assert reply.autonomy == "ask"
    assert reply.sends == "model"
    assert nodes["d2"].policy.autonomy == "manual"


def test_a_model_reply_cannot_send_itself() -> None:
    with pytest.raises(ValidationError):
        NodePolicy(autonomy="auto", sends="model", after_node="d2", after_result="clear")
    NodePolicy(autonomy="ask", sends="model")
    NodePolicy(autonomy="auto", sends="template", after_node="d2", after_result="clear")


def test_an_automatic_send_without_its_check_is_rejected() -> None:
    spec = WorkflowSpecAdapter().export_code("f2_speed_to_lead")
    kept = [node for node in spec.nodes if node.id != "d2"]
    edges = [edge for edge in spec.edges if edge.source != "d2" and edge.target != "d2"]
    broken = spec.model_copy(update={"nodes": kept, "edges": edges})
    with pytest.raises(WorkflowRejected, match="Ask"):
        parse_spec(broken.model_dump(mode="json"))


def test_the_start_step_cannot_be_removed() -> None:
    spec = WorkflowSpecAdapter().export_code("f1_lead_capture")
    kept = [node for node in spec.nodes if node.kind != "start"]
    shorter = spec.model_copy(update={"nodes": kept})
    with pytest.raises(WorkflowRejected, match="start step"):
        guard_replacement(spec, shorter)


def test_diff_names_a_removed_step() -> None:
    spec = WorkflowSpecAdapter().export_code("f1_lead_capture")
    shorter = spec.model_copy(update={"nodes": spec.nodes[1:]})
    diff = diff_specs(spec, shorter)
    assert diff["removed_nodes"] == [spec.nodes[0].title]
    assert diff["added_nodes"] == []
