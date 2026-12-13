"""Run a flow, then follow handoffs. Each hop is one graph event."""

from northcrest_contracts.state import GraphState
from northcrest_governance.service import GovernanceService

from northcrest_agents.actions import HANDLERS
from northcrest_agents.catalog import F1, F22, FLOWS
from northcrest_agents.compiler import compile_flow, default_gate
from northcrest_agents.routes import ROUTES

_GRAPHS = {name: compile_flow(spec, ROUTES, HANDLERS) for name, spec in FLOWS.items()}


class JourneyRunner:
    def __init__(self, gate: GovernanceService | None = None) -> None:
        self._gate = gate
        if gate is None:
            self._graphs = _GRAPHS
            self._screen = default_gate()
            return
        self._graphs = {name: compile_flow(spec, ROUTES, HANDLERS, gate) for name, spec in FLOWS.items()}
        self._screen = gate

    def run(self, state: GraphState, start: str = F1, max_hops: int = 16) -> tuple[GraphState, list[dict]]:
        events: list[dict] = []
        current = dict(state)
        flow, stopped = self._open(current, start)
        if stopped:
            return current, events
        hops = 0
        while flow and hops < max_hops:
            if current.get("policy_blocked"):
                break
            spec = FLOWS[flow]
            started = self._screen.begin_run(spec.agent)
            current["policy_version"] = started.policy_version
            current["governance_run_id"] = started.run_id
            if started.blocked:
                current["workflow_status"] = started.status
                events.append(_event(flow, spec, started.status, started.policy_version))
                break
            current["handoff_flow"] = None
            current["active_flow"] = flow
            current = self._graphs[flow].invoke(current, {"recursion_limit": 80})
            events.append(_event(flow, spec, current.get("workflow_status") or "running", started.policy_version))
            flow = current.get("handoff_flow") or None
            hops += 1
        return current, events

    def _open(self, current: dict, start: str) -> tuple[str | None, bool]:
        text = str(current.get("problem_description") or current.get("customer_utterance") or "")
        if not text:
            return start, False
        source = _source(current)
        screened = self._screen.screen_inbound(text, source)
        current["verifier_trace"] = [screened.trace_line()]
        if current.get("problem_description"):
            current["problem_description"] = screened.text
        elif current.get("customer_utterance"):
            current["customer_utterance"] = screened.text
        if screened.outcome not in {"block", "quarantine"}:
            return start, False
        current["problem_description"] = ""
        current["customer_utterance"] = ""
        current["workflow_status"] = screened.outcome
        if not screened.emergency:
            return None, True
        current["emergency"] = True
        current["workflow_status"] = "handed_off"
        return F22, False


def _source(state: dict) -> str:
    channel = str(state.get("channel") or "")
    if channel in {"sms", "email", "voice"}:
        return channel
    if state.get("raw_payload"):
        return "webhook"
    return "lead"


def _event(flow: str, spec, status: str, policy_version: int) -> dict:
    return {
        "flow": flow,
        "agent": spec.agent,
        "sector": spec.sector,
        "status": status,
        "summary": f"{spec.agent} finished {flow}",
        "policy_version": policy_version,
    }
