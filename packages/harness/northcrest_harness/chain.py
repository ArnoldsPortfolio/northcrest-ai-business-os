"""Run a scripted or hybrid module one step at a time. No model-chosen tools."""

from collections.abc import Callable
from dataclasses import dataclass

from northcrest_core.consent import ConsentLookup

from northcrest_harness.errors import Exhausted, HarnessBlocked, HarnessRefused
from northcrest_harness.events import RunEvent, RunResult
from northcrest_harness.gates import AutonomyGate, ConsentGate, InputGate, StepPolicy, VerifierGate
from northcrest_harness.registry import ToolRegistry
from northcrest_harness.retry import RetryBudget
from northcrest_harness.session import StaffSession, stamp_session

Handler = Callable[[dict, ToolRegistry], dict]


@dataclass(frozen=True)
class ChainStep:
    policy: StepPolicy
    run: Handler


class ChainModule:
    """A flow the chain runner can execute."""

    key = ""
    name = ""

    def ports(self) -> tuple[str, ...]:
        return ()

    def steps(self) -> tuple[ChainStep, ...]:
        return ()

    def allows_agent(self) -> bool:
        return False


class ChainHarness:
    """Hosted by the API process. The same object runs every scripted flow."""

    def __init__(self, records: ConsentLookup | None = None) -> None:
        self._input = InputGate()
        self._autonomy = AutonomyGate()
        self._verifier = VerifierGate(records)
        self._consent = ConsentGate()
        self._retry = RetryBudget()

    def run(self, module: ChainModule, payload: dict, session: StaffSession, tools: dict[str, object]) -> RunResult:
        state = stamp_session(payload, session)
        state["flow"] = module.key
        try:
            state["text"] = self._input.admit(str(state.get("text") or ""))
        except HarnessBlocked as exc:
            return _done(module.key, "blocked", {"error": str(exc)}, (RunEvent("screen", "failed", detail=str(exc)),))
        registry = ToolRegistry(module.ports(), tools)
        events: list[RunEvent] = []
        for step in module.steps():
            event, stop = self._one(step, state, session, registry)
            events.append(event)
            if stop:
                break
        status = _status(state, events)
        return _done(module.key, status, state, tuple(events))

    def _one(self, step: ChainStep, state: dict, session: StaffSession, registry: ToolRegistry) -> tuple[RunEvent, bool]:
        decision = self._autonomy.decide(step.policy, state)
        if not decision.run:
            return RunEvent(step.policy.step_id, "failed", detail=decision.reason), True
        kind = step.policy.action_kind or (str(state.get("send_action") or "") if step.policy.autonomy == "auto" else "")
        if kind:
            checked = StepPolicy(step.policy.step_id, step.policy.title, step.policy.sends, step.policy.autonomy, step.policy.port, kind)
            refusal = self._verifier.refusal(session, checked, state, _arguments(state))
            if refusal:
                state["error"] = refusal
                state["sent"] = False
                return RunEvent(step.policy.step_id, "failed", detail=refusal), True
        try:
            output, attempt = self._retry.call(lambda attempt: step.run(state, registry))
        except (Exhausted, HarnessRefused) as exc:
            state["error"] = str(exc)
            state["handoff"] = "F23"
            return RunEvent(step.policy.step_id, "failed", detail=str(exc)), True
        state.update(output)
        status = "waiting" if step.policy.sends == "model" else "succeeded"
        stop = bool(output.get("handoff") or output.get("stop"))
        return RunEvent(step.policy.step_id, status, attempt), stop


def consent_of(state: dict) -> str:
    return ConsentGate().evaluate(state)


def _arguments(state: dict) -> dict:
    return {
        "body": str(state.get("pending_body") or ""),
        "channel": str(state.get("channel") or ""),
        "phone": str(state.get("phone") or ""),
        "email": str(state.get("email") or ""),
        "to": str(state.get("phone") or state.get("email") or ""),
        "handoff_reason": str(state.get("handoff_reason") or ""),
    }


def _status(state: dict, events: list[RunEvent]) -> str:
    if state.get("handoff") == "F23":
        return "dead_letter"
    if state.get("handoff"):
        return "escalated"
    if any(event.status == "failed" for event in events):
        return "blocked"
    if state.get("consent") == "defer":
        return "deferred"
    if state.get("consent") == "block":
        return "blocked"
    return "succeeded"


def _done(flow: str, status: str, output: dict, events: tuple[RunEvent, ...]) -> RunResult:
    public = {key: value for key, value in output.items() if key != "role"}
    return RunResult(flow, status, public, events)
