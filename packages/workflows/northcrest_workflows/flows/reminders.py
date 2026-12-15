"""F6. Closed reply labels. Ambiguous is not a yes."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry

_CONFIRM = frozenset({"confirm", "yes", "y"})
_MOVE = frozenset({"reschedule", "move"})
_CANCEL = frozenset({"cancel"})
_STOP = frozenset({"stop", "unsubscribe", "quit", "end"})


class ReminderModule(ChainModule):
    key = "F6"
    name = "Reminders and no-show"

    def steps(self) -> tuple[ChainStep, ...]:
        return (ChainStep(StepPolicy("d5", "Read the reply"), _read),)


def _read(state: dict, _tools: ToolRegistry) -> dict:
    word = str(state.get("reply") or "").strip().lower()
    if word in _STOP:
        return {"label": "stop", "sent": False, "stop": True}
    if word in _CONFIRM:
        return {"label": "confirm", "handoff": "F9", "sent": False}
    if word in _MOVE:
        return {"label": "reschedule", "handoff": "F5", "sent": False}
    if word in _CANCEL:
        return {"label": "cancel", "handoff": "F13", "sent": False}
    if word:
        return {"label": "unclear", "clarification": True, "sent": False, "stop": True}
    if int(state.get("minutes_past") or 0) >= 15:
        return {"label": "no_show", "handoff": "F13", "sent": False}
    return {"label": "waiting", "sent": False}
