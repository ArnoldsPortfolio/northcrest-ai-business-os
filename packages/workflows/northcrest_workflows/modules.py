"""F2–F23 as feature modules. Each one has a port and the diagram is the spec.

F1 stays the runnable lead graph. These modules do not compile their own graphs.
A tenant can use a module only when a platform admin has turned it on.
"""

from dataclasses import dataclass

from northcrest_workflows.catalog_data import CATALOG
from northcrest_workflows.diagrams import diagram_for
from northcrest_workflows.errors import WorkflowRejected


@dataclass(frozen=True)
class WorkflowModule:
    """One F-workflow module. `port` is the integration it is allowed to call."""

    key: str
    name: str
    department: str
    summary: str
    port: str
    image: str

    def accept(self, enabled: bool) -> dict:
        if not enabled:
            raise WorkflowRejected(f"{self.key} is off for this tenant")
        return {"module": self.key, "port": self.port, "accepted": True, "image": self.image}


def module_registry() -> dict[str, WorkflowModule]:
    found: dict[str, WorkflowModule] = {}
    for meta in CATALOG:
        if meta.id == "F1":
            continue
        diagram = diagram_for(meta.id)
        image = diagram.image if diagram is not None else ""
        port = meta.ports[0] if meta.ports else ""
        found[meta.id] = WorkflowModule(meta.id, meta.name, meta.department, meta.summary, port, image)
    return found


def module_for(key: str) -> WorkflowModule:
    found = module_registry().get(key)
    if found is None:
        raise WorkflowRejected("Unknown workflow module")
    return found


def is_module(key: str) -> bool:
    return key in module_registry()
