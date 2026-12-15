"""F3. The voice receptionist may read and confirm a slot. It may not book or charge."""

from northcrest_harness.events import RunResult
from northcrest_harness.loop import AgentLoop, AgentModel
from northcrest_harness.session import StaffSession

_TOOLS = ("snapshot", "knowledge", "confirm_slot")


def run_voice(payload: dict, session: StaffSession, model: AgentModel, tools: dict[str, object]) -> RunResult:
    allowed = {name: tools[name] for name in _TOOLS if name in tools}
    return AgentLoop().turn("voice_receptionist", payload, session, model, _TOOLS, allowed)
