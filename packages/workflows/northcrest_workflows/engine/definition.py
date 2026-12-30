"""A workflow as plain data: a trigger and an ordered list of typed steps. Domain workflows are written in this shape and nothing else.

Think of a recipe card. The card says what happens and in what order; the engine is the cook who follows it, keeps the place when
interrupted, and stops at "wait for the owner's signature".
"""

from dataclasses import dataclass, field

STEP_TYPES = ("auto", "notify", "approval_gate", "human_only", "wait")
DEFAULT_GATE_SECONDS = 30 * 24 * 3600


@dataclass(frozen=True)
class Retry:
    max_attempts: int = 3
    backoff_seconds: float = 0.0


@dataclass(frozen=True)
class Step:
    key: str
    type: str
    action: str = ""  # auto/notify: handler name. approval_gate: the action kind the policy engine judges.
    timeout_seconds: float | None = None  # gate: how long it waits. wait: how long it sleeps. human_only: the SLA.
    retry: Retry = field(default_factory=Retry)
    compensate: str = ""  # handler name that undoes this step if the run later fails or is rejected
    role: str = ""  # human_only: the role whose queue gets the task
    escalate_to: tuple[str, ...] = ()  # human_only: next roles, in order, if the SLA is breached
    approvers: tuple[str, ...] = ("owner", "admin")  # approval_gate: roles that may answer
    title: str = ""

    def __post_init__(self) -> None:
        if self.type not in STEP_TYPES:
            raise ValueError(f"Step {self.key}: type must be one of {', '.join(STEP_TYPES)}")
        needs = {"auto": "action", "notify": "action", "approval_gate": "action", "human_only": "role", "wait": "timeout_seconds"}[self.type]
        if not getattr(self, needs):
            raise ValueError(f"Step {self.key}: a {self.type} step needs {needs}")
        if self.retry.max_attempts < 1:
            raise ValueError(f"Step {self.key}: at least one attempt")


@dataclass(frozen=True)
class Workflow:
    key: str
    trigger: str
    steps: tuple[Step, ...]

    def __post_init__(self) -> None:
        keys = [step.key for step in self.steps]
        if not self.steps or len(set(keys)) != len(keys):
            raise ValueError(f"Workflow {self.key}: steps must be present and have unique keys")

    def index(self, key: str) -> int:
        return [step.key for step in self.steps].index(key)
