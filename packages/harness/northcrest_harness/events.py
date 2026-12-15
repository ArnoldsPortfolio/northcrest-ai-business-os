"""Per-step run events. The shape matches the canvas pill: node_key and status."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RunEvent:
    step_id: str
    status: str
    attempt: int = 1
    detail: str = ""

    def as_step(self) -> dict:
        return {"node_key": self.step_id, "status": self.status, "attempt": self.attempt}


@dataclass
class RunResult:
    flow: str
    status: str
    output: dict
    events: tuple[RunEvent, ...] = field(default_factory=tuple)

    def snapshot(self) -> dict:
        trace = [event.step_id for event in self.events if event.status == "succeeded"]
        return {
            "status": self.status,
            "flow": self.flow,
            "output": {"trace": trace, **self.output},
            "steps": [event.as_step() for event in self.events],
        }
