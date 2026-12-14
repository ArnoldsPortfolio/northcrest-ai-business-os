"""The canvas graph for one F-workflow.

F1's edges come from the compiled lead graph. F2–F23 use the arrows in the
exported diagram.
"""

from northcrest_workflows.diagram_edges import DIAGRAM_EDGES
from northcrest_workflows.f1.spec import F1_STEPS


def edges_for(node_key: str) -> tuple[tuple[str, str, str], ...]:
    if node_key == "F1":
        return _engine_edges()
    return DIAGRAM_EDGES.get(node_key, ())


def _engine_edges() -> tuple[tuple[str, str, str], ...]:
    rows: list[tuple[str, str, str]] = []
    for step in F1_STEPS:
        if step.next_id:
            rows.append((step.id, step.next_id, ""))
        rows.extend((step.id, target, label) for label, target in step.branches)
    return tuple(rows)
