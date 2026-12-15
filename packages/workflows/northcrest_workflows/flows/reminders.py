"""F6. A model reads free text. The customer hears a template unless the tenant flag is on."""

from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import StepPolicy
from northcrest_harness.registry import ToolRegistry

from northcrest_workflows.flows.reply_intent import interpret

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
    if not word:
        if int(state.get("minutes_past") or 0) >= 15:
            return {"label": "no_show", "handoff": "F13", "sent": False}
        return {"label": "waiting", "sent": False}
    if state.get("sms_consent") is False and not state.get("email"):
        return {"label": "no_channel", "sent": False, "stop": True}
    read = interpret(word, free_form=state.get("free_form_replies") is True)
    if read["escalate"]:
        return {**read, "handoff": "F22", "sent": False}
    handoff = {"confirm": "F9", "reschedule": "F5", "cancel": "F13"}.get(read["label"], "")
    return {**read, "handoff": handoff, "sent": False}
