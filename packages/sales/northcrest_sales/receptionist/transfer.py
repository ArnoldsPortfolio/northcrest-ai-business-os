"""Shared transfer control. The model or code may start a transfer. Either is enough."""

from __future__ import annotations

from dataclasses import dataclass

from northcrest_sales.receptionist.guards import TransferCue, phrase_is_affirmed
from northcrest_sales.receptionist.ordinary import diagnosis_question, ordinary_turn, settings_question

JUDGMENT_PHRASES = (
    "price quote",
    "how much",
    "what do you charge",
    "give me a quote",
    "need a quote",
    "need an estimate",
    "what's the price",
    "what is the price",
    "complaint",
    "complain",
    "not satisfied",
    "unhappy with",
    "billing",
    "my last bill",
    "on my bill",
    "charge on my",
    "overcharged",
    "refund",
    "warranty",
    "guarantee",
    "job status",
    "where is the technician",
    "diagnose",
    "diagnosis",
    "what's wrong with",
    "what is wrong with",
    "what's wrong",
    "what is wrong",
)

HOLD_LINE = "I'll connect you with someone who can help. Please hold."
CALLBACK_LINE = "Nobody is free to take the call. I have your message and the team will call you back."
MAX_TOOL_FAILURES = 2


@dataclass(frozen=True)
class TransferPlan:
    speak: str
    summary: str
    reason: str
    answered: bool
    urgent_callback: bool


class TransferControl:
    """Code-side transfer triggers, plus the spoken handoff and unanswered callback."""

    def __init__(self, port, *, published_fee: str = "") -> None:
        self._port = port
        self._cue = TransferCue()
        self._published_fee = published_fee.strip()
        self.tool_failures = 0

    def code_wants_transfer(self, text: str, *, misses: int = 0) -> str:
        heard = str(text or "").strip()
        if not heard:
            return ""
        if self._cue.wants_human(heard):
            return "caller asked for a person"
        if self._cue.sounds_angry(heard):
            return "caller is upset"
        if misses >= 2:
            return "two failed attempts to understand"
        if self.tool_failures >= MAX_TOOL_FAILURES:
            return "repeated tool failures"
        if diagnosis_question(heard):
            return "needs a person for diagnosis"
        topic = self._judgment_topic(heard)
        if topic:
            return topic
        return ""

    def note_tool_failure(self) -> None:
        self.tool_failures += 1

    def start(self, reason: str, summary: str, callback_number: str = "") -> TransferPlan:
        result = self._port.transfer_to_human(reason, summary)
        answered = bool(result.get("answered"))
        if answered:
            return TransferPlan(HOLD_LINE, summary, reason, True, False)
        callback = self._port.take_message(reason, summary, callback_number)
        speak = CALLBACK_LINE if callback.get("saved") else HOLD_LINE
        return TransferPlan(speak, summary, reason, False, True)

    def _judgment_topic(self, text: str) -> str:
        low = text.lower()
        if self._published_fee and self._published_fee.lower() in low:
            return ""
        if settings_question(text, self._published_fee) or ordinary_turn(text, self._published_fee):
            return ""
        if any(phrase in low for phrase in ("visit fee", "charge for a visit", "how much is a visit")):
            return ""
        if any(phrase in low for phrase in ("how much", "what do you charge")) and "visit" in low:
            return ""
        for phrase in JUDGMENT_PHRASES:
            if phrase_is_affirmed(text, phrase):
                return f"needs a person for {phrase}"
        return ""
