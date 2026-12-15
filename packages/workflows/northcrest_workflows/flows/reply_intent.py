"""Classify a reminder reply. Templates speak. A free-form reply is off unless the tenant allows it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ReplyIntent:
    label: str
    slot: str
    confidence: float


class MockReplyClassifier:
    """Understands a few natural phrases without a network call."""

    def classify(self, text: str) -> ReplyIntent:
        lowered = (text or "").lower()
        if "tuesday" in lowered and any(word in lowered for word in ("yeah", "works", "yes", "fine")):
            return ReplyIntent("confirm", "tuesday", 0.91)
        if any(word in lowered for word in ("maybe", "not sure", "later")):
            return ReplyIntent("unclear", "", 0.42)
        if lowered.strip() in {"yes", "confirm", "y"}:
            return ReplyIntent("confirm", "", 0.95)
        if "reschedule" in lowered or "move" in lowered:
            return ReplyIntent("reschedule", "", 0.9)
        if lowered.strip() == "cancel":
            return ReplyIntent("cancel", "", 0.9)
        if lowered.strip():
            return ReplyIntent("unclear", "", 0.3)
        return ReplyIntent("unclear", "", 0.0)


_TEMPLATES = {
    "confirm": "You're confirmed{slot}. We'll see you then.",
    "reschedule": "We can move this. Reply with a day that works.",
    "cancel": "This visit is cancelled. Reply if you want a new time.",
    "unclear": "I didn't catch that. A person on the team will follow up.",
}


def template_for(intent: ReplyIntent) -> str:
    slot = f" for {intent.slot}" if intent.slot else ""
    return _TEMPLATES.get(intent.label, _TEMPLATES["unclear"]).format(slot=slot)


def interpret(text: str, *, free_form: bool, classifier: MockReplyClassifier | None = None) -> dict:
    """STOP is handled by the caller. Low confidence escalates. Free-form defaults off."""
    found = (classifier or MockReplyClassifier()).classify(text)
    if found.confidence < 0.7 or found.label == "unclear":
        unclear = ReplyIntent("unclear", "", found.confidence)
        return _result(unclear, template_for(unclear), escalate=True, free_form=False)
    reply = text.strip() if free_form else template_for(found)
    return _result(found, reply, escalate=False, free_form=free_form)


def _result(intent: ReplyIntent, reply: str, *, escalate: bool, free_form: bool) -> dict:
    return {
        "label": intent.label,
        "slot": intent.slot,
        "confidence": intent.confidence,
        "reply": reply,
        "escalate": escalate,
        "free_form": free_form,
    }
