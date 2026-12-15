"""The tool loop. Only the three approved agents may enter it."""

from collections.abc import Callable
from typing import Protocol

from northcrest_harness.errors import HarnessRefused
from northcrest_harness.events import RunEvent, RunResult
from northcrest_harness.gates import InputGate, StepPolicy, VerifierGate
from northcrest_harness.registry import ToolRegistry
from northcrest_harness.session import StaffSession, stamp_session

_AGENTS = frozenset({"voice_receptionist", "personal_assistant", "sales_follow_up"})
_CAP = 4


class AgentModel(Protocol):
    def next_action(self, message: str, observations: tuple[str, ...]) -> dict: ...


class AgentLoop:
    """One capped turn. The model picks a tool from the registry, or it stops."""

    def __init__(self) -> None:
        self._input = InputGate()
        self._verifier = VerifierGate()

    def turn(
        self,
        agent_key: str,
        payload: dict,
        session: StaffSession,
        model: AgentModel,
        allowed: tuple[str, ...],
        tools: dict[str, object],
    ) -> RunResult:
        if agent_key not in _AGENTS:
            raise HarnessRefused("this flow is not an agent")
        state = stamp_session(payload, session)
        message = self._input.admit(str(state.get("text") or ""))
        registry = ToolRegistry(allowed, tools)
        observations: list[str] = []
        events: list[RunEvent] = []
        for index in range(_CAP):
            action = model.next_action(message, tuple(observations))
            if action.get("type") == "final":
                state["reply"] = str(action.get("text") or "")
                events.append(RunEvent(f"turn-{index}", "succeeded"))
                return RunResult(agent_key, "succeeded", state, tuple(events))
            name = str(action.get("name") or "")
            refusal = self._tool_refusal(session, name, state)
            if refusal:
                events.append(RunEvent(name or "tool", "failed", detail=refusal))
                return RunResult(agent_key, "blocked", state, tuple(events))
            tool = registry.require(name)
            caller = getattr(tool, "read", None)
            if not isinstance(caller, Callable):
                raise HarnessRefused(f"{name} is not a read")
            found = caller(action.get("arguments") or {})
            observations.append(str(found))
            events.append(RunEvent(name, "succeeded", index + 1))
        state["error"] = "loop cap"
        return RunResult(agent_key, "blocked", state, tuple(events))

    def _tool_refusal(self, session: StaffSession, name: str, state: dict) -> str:
        step = StepPolicy(name or "tool", name, action_kind=name)
        return self._verifier.refusal(session, step, state, {})
