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
FOLLOW_UP_LINE = "Nobody is free to take the call, and I could not save a message. Please stay on the line or call back so the team can follow up."
EMERGENCY_FOLLOW_UP_LINE = "Nobody is free to take the call, and I could not save a message. Once you are safe, please call us back."
MAX_TOOL_FAILURES = 2

OPERATOR_MESSAGES = {
    "hold_announced": "The hold line is ready to speak before the transfer dial starts.",
    "answered": "A person accepted the transfer.",
    "callback_saved": "Nobody accepted the transfer. The callback message was saved.",
    "callback_unsaved": "Nobody accepted the transfer and the callback message was not saved. The call needs follow-up.",
    "already_started": "A transfer is already in progress or finished on this call, so a second dial was not started.",
}


@dataclass(frozen=True)
class TransferPlan:
    """Spoken handoff and the recorded outcome of one transfer attempt."""

    speak: str
    summary: str
    reason: str
    answered: bool
    urgent_callback: bool
    hold_line: str = HOLD_LINE
    saved: bool = False
    needs_follow_up: bool = False
    status: str = ""
    operator_message: str = ""

    def tool_result(self) -> dict[str, object]:
        """Return the structured transfer result the verifier can treat as truth.

        Args:
            None.

        Returns:
            answered, status, saved, and needs_follow_up from this attempt.
        """
        return {
            "ok": True,
            "answered": self.answered,
            "status": self.status,
            "saved": self.saved,
            "needs_follow_up": self.needs_follow_up,
            "summary": self.summary,
            "reason": self.reason,
        }


class TransferControl:
    """Code-side transfer triggers, plus the spoken handoff and unanswered callback."""

    def __init__(self, port, *, published_fee: str = "") -> None:
        self._port = port
        self._cue = TransferCue()
        self._published_fee = published_fee.strip()
        self.tool_failures = 0
        self.hold_announced = False

    def code_wants_transfer(self, text: str, *, misses: int = 0) -> str:
        """Return a transfer reason when code, not the model, must start a handoff.

        Args:
            text: The latest caller utterance.
            misses: Failed understand attempts on this call.

        Returns:
            A short reason, or an empty string when no code transfer is required.
        """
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
        """Count one failed tool check toward the transfer bound.

        Args:
            None.

        Returns:
            None.
        """
        self.tool_failures += 1

    def announce_hold(self) -> str:
        """Mark the hold line as spoken before any dial.

        Args:
            None.

        Returns:
            The hold line the caller should hear before the phone rings.
        """
        self.hold_announced = True
        return HOLD_LINE

    def start(self, reason: str, summary: str, callback_number: str = "", *, hold: bool = True, emergency: bool = False) -> TransferPlan:
        """Dial after the hold line, then handle answered, saved, or unsaved outcomes.

        Args:
            reason: Why this call is being transferred.
            summary: The short summary for the human. Built by code from collected slots.
            callback_number: The caller's callback number when one was collected.
            hold: When false, skip the hold line. An emergency uses this so the
                caller hears only the safety line before the dial.
            emergency: When true, an unsaved callback uses the emergency follow-up
                line instead of the ordinary stay-on-the-line wording.

        Returns:
            The transfer plan. The hold line is announced before the port is called
            unless hold is false. An unanswered transfer with a failed save uses the
            follow-up line, never the hold line as a false promise that someone is coming.
        """
        if hold:
            self.announce_hold()
        result = self._dial(reason, summary)
        if _answered(result):
            return self._answered_plan(reason, summary, hold=hold)
        return self._unanswered_plan(reason, summary, callback_number, hold=hold, emergency=emergency)

    def _dial(self, reason: str, summary: str) -> dict:
        """Call the transfer port after the hold line has been announced.

        Args:
            reason: Why this call is being transferred.
            summary: The short summary for the human.

        Returns:
            The port result. A missing or non-dict result is treated as unanswered.
        """
        result = self._port.transfer_to_human(reason, summary)
        return result if isinstance(result, dict) else {}

    def _answered_plan(self, reason: str, summary: str, *, hold: bool = True) -> TransferPlan:
        """Build the plan for an accepted transfer.

        Args:
            reason: Why this call is being transferred.
            summary: The short summary for the human.
            hold: When false, the spoken line stays empty so an emergency can
                keep the safety line alone.

        Returns:
            A plan whose spoken line is the hold line already announced, or empty
            when hold was skipped.
        """
        return TransferPlan(
            speak=HOLD_LINE if hold else "",
            summary=summary,
            reason=reason,
            answered=True,
            urgent_callback=False,
            hold_line=HOLD_LINE if hold else "",
            saved=False,
            needs_follow_up=False,
            status="answered",
            operator_message=OPERATOR_MESSAGES["answered"],
        )

    def _unanswered_plan(self, reason: str, summary: str, callback_number: str, *, hold: bool = True, emergency: bool = False) -> TransferPlan:
        """Take a callback message after nobody accepted the transfer.

        Args:
            reason: Why this call is being transferred.
            summary: The short summary for the human.
            callback_number: The caller's callback number when one was collected.
            hold: When false, the spoken line is only the callback or follow-up line.
            emergency: When true and the message was not saved, use the emergency follow-up line.

        Returns:
            A saved-callback plan, or a follow-up plan when the message was not saved.
        """
        callback = self._port.take_message(reason, summary, callback_number)
        saved = isinstance(callback, dict) and bool(callback.get("saved"))
        if saved:
            outcome = CALLBACK_LINE
        elif emergency:
            outcome = EMERGENCY_FOLLOW_UP_LINE
        else:
            outcome = FOLLOW_UP_LINE
        speak = _spoken_after_hold(outcome) if hold else outcome
        return TransferPlan(
            speak=speak,
            summary=summary,
            reason=reason,
            answered=False,
            urgent_callback=True,
            hold_line=HOLD_LINE if hold else "",
            saved=saved,
            needs_follow_up=not saved,
            status="callback_saved" if saved else "needs_follow_up",
            operator_message=OPERATOR_MESSAGES["callback_saved" if saved else "callback_unsaved"],
        )

    def _judgment_topic(self, text: str) -> str:
        """Return a human-judgment transfer reason, or empty when code may answer.

        Args:
            text: The latest caller utterance.

        Returns:
            A reason string, or empty when the utterance is not a judgment topic.
        """
        low = text.lower()
        if self._published_fee and self._published_fee.lower() in low:
            return ""
        if settings_question(text, self._published_fee) or ordinary_turn(text, self._published_fee):
            return ""
        if any(phrase in low for phrase in ("visit fee", "charge for a visit", "how much is a visit")):
            return ""
        if _asks_visit_charge(low):
            return ""
        for phrase in JUDGMENT_PHRASES:
            if phrase_is_affirmed(text, phrase) and not _transfer_phrase_negated(text, phrase):
                return f"needs a person for {phrase}"
        return ""


def _asks_visit_charge(low: str) -> bool:
    """Return whether the caller asked the charge to come look at a problem.

    Args:
        low: Lowercased caller text.

    Returns:
        True for a visit-fee question. A repair price quote is not included.
    """
    if "quote" in low or "estimate" in low:
        return False
    charge = "what do you charge" in low or "how much" in low
    return charge and ("come look" in low or "visit" in low or "problem" in low)


def _transfer_phrase_negated(text: str, phrase: str) -> bool:
    """Return whether a transfer phrase is declined with isn't or is not.

    Args:
        text: The caller utterance.
        phrase: The judgment phrase.

    Returns:
        True when the phrase is negated. This check is only for person transfers.
    """
    low = str(text or "").lower()
    found = low.find(phrase)
    if found < 0:
        return False
    window = low[max(0, found - 24) : found]
    return "isn't" in window or "is not" in window or "not about" in window


def _answered(result: dict) -> bool:
    """Return whether the port reported an accepted transfer.

    Args:
        result: The transfer port result.

    Returns:
        True only when answered is true.
    """
    return bool(result.get("answered"))


def _spoken_after_hold(outcome_line: str) -> str:
    """Join the hold line with the line spoken after an unanswered dial.

    Args:
        outcome_line: The callback or follow-up line.

    Returns:
        Both lines, so the caller hears hold first and the outcome after the ring.
    """
    return f"{HOLD_LINE} {outcome_line}"
