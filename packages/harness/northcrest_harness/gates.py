"""Autonomy, input screening, and the verifier. Each class does one check."""

from dataclasses import dataclass

from northcrest_governance.engine import PolicyEngine
from northcrest_governance.models import CandidateAction
from northcrest_governance.permissions import ToolPermissions
from northcrest_governance.threats import RuleThreatScreen
from northcrest_governance.verifier import DeterministicVerifier

from northcrest_harness.errors import HarnessBlocked
from northcrest_harness.session import StaffSession

_STOP = frozenset({"STOP", "UNSUBSCRIBE", "CANCEL", "QUIT", "END"})


@dataclass(frozen=True)
class StepPolicy:
    step_id: str
    title: str
    sends: str = "none"
    autonomy: str = "manual"
    port: str = ""
    action_kind: str = ""
    requires_clear: bool = False


@dataclass(frozen=True)
class AutonomyDecision:
    run: bool
    send: bool
    reason: str


class InputGate:
    """Screens customer text before a step uses it."""

    def __init__(self, screen: RuleThreatScreen | None = None) -> None:
        self._screen = screen or RuleThreatScreen()

    def admit(self, text: str) -> str:
        verdict = self._screen.screen(text or "", "harness")
        if verdict.outcome in {"block", "quarantine"}:
            raise HarnessBlocked(verdict.threat_class or verdict.outcome)
        return verdict.text


class AutonomyGate:
    """Auto is a template after a clear emergency check. A model reply stays in Ask."""

    def decide(self, step: StepPolicy, state: dict) -> AutonomyDecision:
        if step.autonomy == "agent":
            return AutonomyDecision(False, False, "agent is refused on this step")
        if step.sends == "model" and step.autonomy != "ask":
            return AutonomyDecision(False, False, "a model reply stays in ask")
        if step.sends == "model":
            return AutonomyDecision(True, False, "draft only")
        if step.autonomy == "auto":
            return self._auto(step, state)
        return AutonomyDecision(True, False, "script")

    def _auto(self, step: StepPolicy, state: dict) -> AutonomyDecision:
        if step.sends != "template":
            return AutonomyDecision(False, False, "auto is only a template")
        if step.requires_clear and state.get("emergency") != "clear":
            return AutonomyDecision(False, False, "emergency check is not clear")
        return AutonomyDecision(True, True, "template")


class VerifierGate:
    """The deterministic verifier runs before any external tool call."""

    def __init__(self) -> None:
        self._rules = DeterministicVerifier(PolicyEngine(), ToolPermissions())

    def refusal(self, session: StaffSession, step: StepPolicy, state: dict, arguments: dict) -> str:
        if not step.action_kind:
            return ""
        candidate = CandidateAction(
            agent_key=str(state.get("flow") or "harness"),
            action_kind=step.action_kind,
            role=session.role,
            arguments=arguments,
            schema={},
            session_tenant_id=session.tenant_id,
            text=str(arguments.get("body") or ""),
            facts=_facts(state),
        )
        verdict = self._rules.verify(candidate)
        if verdict.verdict == "block":
            return verdict.reasons[0] if verdict.reasons else "blocked"
        return ""


class ConsentGate:
    """F19. Flags only. A model does not decide consent."""

    def evaluate(self, state: dict) -> str:
        text = str(state.get("text") or "").strip().upper()
        if text in _STOP or state.get("do_not_contact") is True:
            return "block"
        if state.get("quiet_hours") is True:
            return "defer"
        channel, _action = delivery_channel(state)
        if channel == "none":
            return "block"
        return "allow"


def delivery_channel(state: dict) -> tuple[str, str]:
    """Return the channel and the verifier action. Email is the fallback when SMS is off."""
    if state.get("sms_consent") is not False and state.get("phone"):
        return "sms", "send_sms"
    if state.get("email_consent") is not False and state.get("email"):
        return "email", "send_email"
    return "none", ""


def _facts(state: dict) -> dict:
    channel = str(state.get("channel") or "")
    facts = {
        "do_not_contact": state.get("do_not_contact", False),
        "suppressed": state.get("suppressed", False),
        "owner_approves": state.get("owner_approves") is True,
        "sms_consent": True,
        "email_consent": True,
    }
    if channel == "email":
        facts["email_consent"] = state.get("email_consent", True)
        return facts
    facts["sms_consent"] = state.get("sms_consent", True)
    return facts
