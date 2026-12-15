"""One personal-assistant turn on the shared loop. Read-only. No send."""

from northcrest_harness.events import RunResult
from northcrest_harness.loop import AgentLoop, AgentModel
from northcrest_harness.session import StaffSession

_TOOLS = ("fleet_counts",)


def run_assistant(payload: dict, session: StaffSession, model: AgentModel, tools: dict[str, object]) -> RunResult:
    allowed = {name: tool for name, tool in tools.items() if name in _TOOLS}
    return AgentLoop().turn("personal_assistant", payload, session, model, _TOOLS, allowed)
