"""Run a flow, then follow handoffs. Each hop is one graph event."""

from northcrest_contracts.state import GraphState

from northcrest_agents.actions import HANDLERS
from northcrest_agents.catalog import F1, FLOWS
from northcrest_agents.compiler import compile_flow
from northcrest_agents.routes import ROUTES

_GRAPHS = {name: compile_flow(spec, ROUTES, HANDLERS) for name, spec in FLOWS.items()}


class JourneyRunner:
    def run(self, state: GraphState, start: str = F1, max_hops: int = 16) -> tuple[GraphState, list[dict]]:
        events: list[dict] = []
        flow: str | None = start
        hops = 0
        current = dict(state)
        while flow and hops < max_hops:
            spec = FLOWS[flow]
            current["handoff_flow"] = None
            current["active_flow"] = flow
            current = _GRAPHS[flow].invoke(current, {"recursion_limit": 80})
            events.append(
                {
                    "flow": flow,
                    "agent": spec.agent,
                    "sector": spec.sector,
                    "status": current.get("workflow_status") or "running",
                    "summary": f"{spec.agent} finished {flow}",
                }
            )
            flow = current.get("handoff_flow") or None
            hops += 1
        return current, events
