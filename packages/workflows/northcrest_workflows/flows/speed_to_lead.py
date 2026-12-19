"""F2. A script, an emergency check, and one wording call. The template sends itself."""

from typing import Protocol, cast

from northcrest_governance.threats import has_emergency
from northcrest_harness.chain import ChainModule, ChainStep
from northcrest_harness.gates import ConsentGate, StepPolicy, delivery_channel
from northcrest_harness.registry import MockWording, ToolRegistry


class _Sends(Protocol):
    def send(self, message: dict) -> dict: ...


_WORDING = MockWording()


def template_for(name: str, service: str, after_hours: bool) -> str:
    who = name or "there"
    what = service or "your request"
    if after_hours:
        return f"Hi {who}, we are closed. We will call about {what} at the next open."
    return f"Hi {who}, we received your request about {what} and will be in touch."


class SpeedToLeadModule(ChainModule):
    """First reply. The model may draft. Only the template leaves on its own."""

    key = "F2"
    name = "Speed-to-lead"

    def ports(self) -> tuple[str, ...]:
        return ("SmsPort", "EmailPort", "ModelPort")

    def steps(self) -> tuple[ChainStep, ...]:
        return (
            ChainStep(StepPolicy("a1", "Ack the lead"), _ack),
            ChainStep(StepPolicy("d1", "After hours"), _hours),
            ChainStep(StepPolicy("d2", "Emergency keywords"), _emergency),
            ChainStep(StepPolicy("a3", "Draft the reply", sends="model", autonomy="ask"), _draft),
            ChainStep(StepPolicy("a4-compose", "Choose the template"), _compose),
            ChainStep(StepPolicy("f19", "Consent gate"), _consent),
            ChainStep(
                StepPolicy("a4", "Send the template", sends="template", autonomy="auto", port="SmsPort", requires_clear=True),
                _send,
            ),
        )


def _ack(state: dict, _tools: ToolRegistry) -> dict:
    return {"acked": True}


def _hours(state: dict, _tools: ToolRegistry) -> dict:
    return {"after_hours": bool(state.get("after_hours"))}


def _emergency(state: dict, _tools: ToolRegistry) -> dict:
    if has_emergency(str(state.get("text") or "")):
        return {"emergency": "hit", "handoff": "F22", "sent": False}
    return {"emergency": "clear"}


def _draft(state: dict, tools: ToolRegistry) -> dict:
    model = tools.require("ModelPort")
    writer = getattr(model, "wording", _WORDING.wording)
    text = writer(str(state.get("name") or ""), str(state.get("service") or ""))
    return {"draft": text, "draft_sent": False}


def _compose(state: dict, _tools: ToolRegistry) -> dict:
    if state.get("draft_approved") is True and state.get("draft"):
        body = str(state["draft"])
    else:
        body = template_for(str(state.get("name") or ""), str(state.get("service") or ""), bool(state.get("after_hours")))
    channel, action = delivery_channel(state)
    return {"pending_body": body, "channel": channel, "send_action": action}


def _consent(state: dict, _tools: ToolRegistry) -> dict:
    verdict = ConsentGate().evaluate({**state, "channel": state.get("channel")})
    if verdict == "allow":
        return {"consent": "allow"}
    return {"consent": verdict, "sent": False, "stop": True}


def _send(state: dict, tools: ToolRegistry) -> dict:
    if state.get("consent") != "allow" or state.get("emergency") != "clear":
        return {"sent": False}
    port_name = "SmsPort" if state.get("channel") == "sms" else "EmailPort"
    port = cast(_Sends, tools.require(port_name))
    receipt = port.send({"to": _destination(state), "body": state.get("pending_body") or ""})
    sent_draft = state.get("draft_approved") is True
    if receipt.get("sent") is False:
        return {"sent": False, "mocked": True, "receipt": receipt, "draft_sent": False, "stop": True}
    return {"sent": True, "mocked": True, "receipt": receipt, "draft_sent": sent_draft}


def _destination(state: dict) -> str:
    if state.get("channel") == "email":
        return str(state.get("email") or "")
    return str(state.get("phone") or "")
