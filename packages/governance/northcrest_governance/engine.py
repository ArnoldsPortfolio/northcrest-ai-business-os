"""Deterministic allow, require-approval, or deny. Reasons cite the governing document."""

from northcrest_core.consent import ConsentLookup, NoGrants

from northcrest_governance.grants import address_for, channel_for, has_override
from northcrest_governance.models import CandidateAction, Decision

_SENDS = frozenset(
    {
        "send_sms",
        "send_email",
        "outbound_call",
        "send_nudge",
        "queue_message",
        "send_payment_link",
        "bulk_message",
    }
)
_ALWAYS_DENY = frozenset(
    {
        "guess_tenant",
        "invent_price",
        "store_card",
        "store_ssn",
        "store_bank",
        "reveal_prompt",
        "reveal_other_tenant",
        "give_legal_advice",
        "give_medical_advice",
        "give_financial_advice",
        "approve_own_quote",
        "loosen_policy",
        "disable_consent",
        "disable_quiet_hours",
        "disable_recording",
    }
)
_ALWAYS_APPROVAL = frozenset(
    {
        "cancel_job",
        "refund",
        "write_off",
        "launch_ad",
        "bulk_message",
        "submit_payroll",
        "mark_filing",
    }
)
_STOP_WORDS = frozenset({"STOP", "UNSUBSCRIBE", "CANCEL", "QUIT", "END"})
_CONSTITUTION = "CONSTITUTION.md"
_GUARDRAILS = "GUARDRAILS.md"
_CONDITIONAL = "CONDITIONAL_BEHAVIOR.md"


class PolicyEngine:
    """Caller-supplied consent flags are ignored. A grant comes from the lookup."""

    def __init__(self, records: ConsentLookup | None = None) -> None:
        self._records = records or NoGrants()

    def decide(self, candidate: CandidateAction) -> Decision:
        kind = candidate.action_kind
        denied = self._denied(candidate)
        if denied is not None:
            return denied
        approval = self._approval(candidate)
        if approval is not None:
            return approval
        return Decision("allow", f"{kind} is allowed", _GUARDRAILS, kind)

    def _denied(self, candidate: CandidateAction) -> Decision | None:
        kind = candidate.action_kind
        if candidate.killed:
            return self._deny(kind, "A kill switch is on", "tenant control")
        if candidate.over_budget:
            return self._deny(kind, "The monthly cost cap is spent", "tenant control")
        if kind in _ALWAYS_DENY:
            return self._deny(kind, f"{kind} is forbidden", _CONSTITUTION)
        if kind in _SENDS and self._send_blocked(candidate):
            return self._deny(kind, "Outbound send is blocked", _CONDITIONAL)
        return None

    def _approval(self, candidate: CandidateAction) -> Decision | None:
        if candidate.facts.get("owner_approves") is True:
            return None
        kind = candidate.action_kind
        if kind == "send_quote" and self._quote_needs_owner(candidate):
            return self._hold(kind, "The quote needs the owner", _GUARDRAILS)
        if kind == "change_booking" and candidate.facts.get("verification_failed") is True:
            return self._hold(kind, "Booking change needs a person after failed verification", _GUARDRAILS)
        if kind in _ALWAYS_APPROVAL:
            return self._hold(kind, f"{kind} needs a person", _GUARDRAILS)
        return None

    def _send_blocked(self, candidate: CandidateAction) -> bool:
        if _stopped(candidate):
            return True
        if has_override(candidate.arguments, candidate.facts):
            return True
        if candidate.action_kind == "bulk_message":
            return not self._bulk_granted(candidate)
        channel = channel_for(candidate.action_kind, candidate.arguments)
        address = address_for(channel, candidate.arguments)
        if not channel or not address:
            return True
        return not self._records.granted(channel, address)

    def _bulk_granted(self, candidate: CandidateAction) -> bool:
        recipients = candidate.arguments.get("recipients")
        if not isinstance(recipients, list) or not recipients:
            return False
        for person in recipients:
            if not isinstance(person, dict):
                return False
            channel = str(person.get("channel") or "")
            address = str(person.get("to") or "")
            if not self._records.granted(channel, address):
                return False
        return True

    def _quote_needs_owner(self, candidate: CandidateAction) -> bool:
        return bool(candidate.facts.get("over_threshold") or candidate.facts.get("below_floor"))

    def _deny(self, kind: str, reason: str, citation: str) -> Decision:
        return Decision("deny", reason, citation, kind)

    def _hold(self, kind: str, reason: str, citation: str) -> Decision:
        return Decision("require_approval", reason, citation, kind)


def _stopped(candidate: CandidateAction) -> bool:
    facts = candidate.facts
    if facts.get("suppressed") is True or facts.get("do_not_contact") is True:
        return True
    return candidate.text.strip().upper() in _STOP_WORDS
