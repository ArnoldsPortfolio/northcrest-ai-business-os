"""In-code registry. Sync copies it into workflow_node_definitions for the session tenant.

assistant_department_access (migration 0007) stays the desk's on/off list. Writing F-node
departments into it would look like the owner had saved department state.
"""

from pydantic import BaseModel

from northcrest_workflows.catalog_data import CATALOG, CatalogMeta
from northcrest_workflows.contract import FailurePolicy, WorkflowNode
from northcrest_workflows.errors import WorkflowRejected
from northcrest_workflows.f1.node import f1_node


class StubInput(BaseModel):
    lead_id: str | None = None
    contact_id: str | None = None
    routing_decision: dict | None = None
    score: int | None = None
    pipeline_stage: str = ""
    terminal_status: str = ""


class StubOutput(BaseModel):
    status: str = "not_implemented"


class StubConfig(BaseModel):
    pass


class NodeRegistry:
    def __init__(self, nodes: tuple[WorkflowNode, ...]) -> None:
        self._nodes = {node.id: node for node in nodes}

    def get(self, node_id: str) -> WorkflowNode:
        found = self._nodes.get(node_id)
        if found is None:
            raise WorkflowRejected(f"Unknown node {node_id}")
        return found

    def all(self) -> tuple[WorkflowNode, ...]:
        return tuple(self._nodes[meta.id] for meta in CATALOG if meta.id in self._nodes)


def production_registry() -> NodeRegistry:
    nodes = []
    for meta in CATALOG:
        if meta.id == "F1":
            nodes.append(f1_node())
        else:
            nodes.append(_stub(meta))
    return NodeRegistry(tuple(nodes))


def _stub(meta: CatalogMeta) -> WorkflowNode:
    def build_graph(_ports: object) -> object:
        raise WorkflowRejected(f"{meta.id} is coming soon")

    def read_output(_result: dict) -> StubOutput:
        return StubOutput()

    return WorkflowNode(
        id=meta.id,
        name=meta.name,
        version="0",
        department=meta.department,
        summary=meta.summary,
        input_model=StubInput,
        output_model=StubOutput,
        config_model=StubConfig,
        build_graph=build_graph,
        read_output=read_output,
        ports=meta.ports,
        handoffs=meta.handoffs,
        runnable=False,
        failure=FailurePolicy(),
    )
