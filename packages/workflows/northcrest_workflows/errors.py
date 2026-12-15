"""Workflow failures. Messages stay free of contact details."""


class WorkflowError(Exception):
    """Base for workflow failures the API maps to HTTP."""


class WorkflowRejected(WorkflowError):
    """The graph, config, or payload cannot be accepted."""


class WorkflowNotFound(WorkflowError):
    """The row is missing for this tenant."""


class WorkflowForbidden(WorkflowError):
    """The signed-in role cannot do this."""


class WorkflowConflict(WorkflowError):
    """Another save landed first. The caller must reload or compare."""

    def __init__(self, version: int) -> None:
        super().__init__("This workflow was changed elsewhere. Reload it, or compare versions before saving.")
        self.version = version


class LeadInvalid(WorkflowError):
    """The inbound lead is missing a name or a contact method."""


class NodeTimeout(WorkflowError):
    """A step passed its cooperative deadline."""


class NodeFailed(WorkflowError):
    """A step raised. The executor may retry it."""


class DeadLetter(WorkflowError):
    """Retries are exhausted. The run is closed and handed to F23."""

    def __init__(self, message: str, node_key: str) -> None:
        super().__init__(message)
        self.node_key = node_key
