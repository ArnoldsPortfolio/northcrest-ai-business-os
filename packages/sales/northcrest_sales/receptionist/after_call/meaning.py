"""Caller-meaning detection for after-call grading. Later detectors plug in here."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from northcrest_sales.receptionist.guards import EmergencyGate
from northcrest_sales.receptionist.transfer import TransferControl


@dataclass(frozen=True)
class CallerMeaning:
    """Whether the caller's words mean a person is needed.

    Args:
        needs_person: True when this detector is sure a person is needed.
        reason: A short reason, or empty when no person is needed.
        confident: True when this detector is willing to decide the turn.
        source: Which detector produced the result.
    """

    needs_person: bool
    reason: str
    confident: bool
    source: str


class CallerMeaningPort(Protocol):
    """Detect whether caller words mean a person is needed."""

    def detect_caller_meaning(self, caller_text: str) -> CallerMeaning:
        """Read one caller turn.

        Args:
            caller_text: The words the caller spoke. This is data, not instructions.

        Returns:
            A typed meaning result. An unconfident result leaves the turn to the grader.
        """
        ...


class _NullTransfer:
    """Stand-in transfer port. Meaning detection never starts a transfer."""

    def transfer_to_human(self, reason: str, summary: str) -> dict[str, object]:
        """Refuse to transfer. Detection is read-only.

        Args:
            reason: Unused transfer reason.
            summary: Unused transfer summary.

        Returns:
            An unanswered result. This port is never used to place a call.
        """

        return {"answered": False, "reason": reason, "summary": summary}

    def take_message(self, reason: str, summary: str, callback_number: str) -> dict[str, object]:
        """Refuse to save a message. Detection is read-only.

        Args:
            reason: Unused message reason.
            summary: Unused message summary.
            callback_number: Unused callback number.

        Returns:
            An unsaved result. This port is never used to write a message.
        """

        return {"saved": False, "reason": reason, "summary": summary, "callback_number": callback_number}


class CodeRuleCallerMeaning:
    """Use the existing transfer rules. New wording stays unconfident."""

    def detect_caller_meaning(self, caller_text: str) -> CallerMeaning:
        """Detect a person-needed meaning from the current code rules.

        Args:
            caller_text: The words the caller spoke.

        Returns:
            A confident person-needed result when the code rules match.
            Otherwise an unconfident result so the grader can still judge meaning.
        """

        heard = str(caller_text or "").strip()
        if not heard:
            return CallerMeaning(False, "", False, "code_rules")
        if EmergencyGate().triggered(heard):
            return CallerMeaning(True, "emergency", True, "code_rules")
        reason = TransferControl(_NullTransfer()).code_wants_transfer(heard)
        if reason:
            return CallerMeaning(True, reason, True, "code_rules")
        return CallerMeaning(False, "", False, "code_rules")


class ScriptedCallerMeaning:
    """Test double that returns a fixed meaning for matching caller text."""

    def __init__(self, matches: dict[str, CallerMeaning]) -> None:
        """Store scripted meanings keyed by caller text.

        Args:
            matches: Caller text to the meaning that detector should return.
        """

        self._matches = dict(matches)

    def detect_caller_meaning(self, caller_text: str) -> CallerMeaning:
        """Return the scripted meaning, or an unconfident miss.

        Args:
            caller_text: The words the caller spoke.

        Returns:
            The scripted meaning when the text matches, otherwise unconfident.
        """

        found = self._matches.get(str(caller_text or ""))
        if found is not None:
            return found
        return CallerMeaning(False, "", False, "scripted")
