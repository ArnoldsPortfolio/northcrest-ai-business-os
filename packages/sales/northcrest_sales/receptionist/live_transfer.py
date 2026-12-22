"""Live transfer flow for the conversation core. Independent of the audio bridge."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from northcrest_sales.receptionist.hours import HoursGate
from northcrest_sales.receptionist.transfer_store import MemoryTransferStore, TransferRecord
from northcrest_sales.voice import clean_number

RING_TIMEOUT_SECONDS = 20
CORE_BASE = "/v1/webhooks/signalwire/voice/core-transfer"
ACCEPT_DIGIT = "1"
WHISPER_PROMPT = "Incoming transfer. {summary}. Press 1 to accept this call."

OPERATOR = {
    "disabled": "Live conversation-core transfer is off, so no dial was started.",
    "missing_number": "This company has no transfer number, so the caller is returned and a message is taken.",
    "after_hours": "The office is closed and this is not an emergency, so a message is taken instead of dialing.",
    "requested": "The transfer was recorded as requested.",
    "ringing": "The tenant transfer number is ringing. Voicemail is not an accepted transfer.",
    "accepted": "The human pressed 1, so the transfer is accepted.",
    "declined": "The human did not press 1, so the transfer is not accepted.",
    "voicemail": "The far end did not press 1, so this is treated as voicemail or no accept.",
    "no_answer": "Nobody answered before the ring timeout.",
    "busy": "The transfer number was busy.",
    "failed_dial": "The dial failed.",
    "caller_hangup": "The caller hung up before the transfer finished.",
    "duplicate": "A duplicate or late webhook was ignored. The stored status stays as it was.",
    "wrong_tenant": "This call id does not belong to the company on this webhook.",
    "message_saved": "The caller was returned and a callback message was saved.",
    "message_unsaved": "The caller was returned, but the callback message was not saved.",
}


@dataclass(frozen=True)
class LiveTransferSettings:
    """Tenant transfer settings. The number comes from voice_settings, never the model."""

    tenant_id: str
    call_sid: str
    transfer_number: str
    office_open: bool
    timezone: str = "America/Los_Angeles"
    open_start: str = "08:00"
    open_end: str = "18:00"
    open_days: str = "1,2,3,4,5"
    enabled: bool = False


class LiveTransfer:
    """Speak-hold is owned by TransferControl. This object dials, accepts, and records."""

    def __init__(
        self,
        settings: LiveTransferSettings,
        store: MemoryTransferStore | None = None,
        messages=None,
        *,
        now=None,
        hours: HoursGate | None = None,
    ) -> None:
        self.settings = settings
        self.store = store or MemoryTransferStore()
        self.messages = messages
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._hours = hours or HoursGate()
        self.last_twiml = ""

    def transfer_to_human(self, reason: str, summary: str) -> dict:
        """Start a transfer for this call. Does not wait for a live bridge.

        Args:
            reason: Why the call is transferring. emergency may dial after hours.
            summary: Code-built summary for the human. Not a phone number.

        Returns:
            Structured answered, status, and saved fields. A started dial returns
            ringing until a webhook accepts or fails it.
        """
        if not self.settings.enabled:
            return _result(False, "disabled", False, OPERATOR["disabled"])
        existing = self.store.get(self.settings.tenant_id, self.settings.call_sid)
        if existing is not None:
            return _from_record(existing, OPERATOR["duplicate"], use_message=True)
        urgent = reason.strip().lower() == "emergency"
        decision = self._hours.decide(
            now=self._now(),
            zone=self.settings.timezone,
            settings=self._hours_settings(),
            urgent=urgent,
            transfer_number=self._tenant_number(),
        )
        if not decision.may_dial:
            return self._fail_before_dial(reason, summary, decision.operator_message, "missing_number" if not self._tenant_number() else "after_hours")
        return self._start_ring(reason, summary)

    def take_message(self, reason: str, summary: str, callback_number: str) -> dict:
        """Save a callback message for this call.

        Args:
            reason: Why the message was taken.
            summary: Code-built summary.
            callback_number: Caller callback number, or empty when unknown.

        Returns:
            saved true when the message store accepted the row.
        """
        saved = self._save_message(reason, summary, callback_number)
        status = "message_saved" if saved else "message_unsaved"
        return {"ok": saved, "saved": saved, "status": status, "urgent_callback": True, "operator_message": OPERATOR[status]}

    def whisper_twiml(self) -> str:
        """TwiML played to the human before a bridge. Press 1 to accept.

        Args:
            None.

        Returns:
            Gather TwiML. A missing row hangs up the whisper leg.
        """
        row = self.store.get(self.settings.tenant_id, self.settings.call_sid)
        if row is None:
            return _hangup()
        prompt = WHISPER_PROMPT.format(summary=escape(row.summary or "unknown"))
        action = f"{CORE_BASE}/accept"
        self.last_twiml = (
            '<?xml version="1.0" encoding="UTF-8"?><Response>'
            f'<Gather input="dtmf" numDigits="1" timeout="8" action="{action}" method="POST">'
            f"<Say>{prompt}</Say></Gather><Hangup/></Response>"
        )
        return self.last_twiml

    def accept(self, digits: str) -> dict:
        """Accept only when the human presses 1.

        Args:
            digits: DTMF digits from the whisper Gather.

        Returns:
            Structured result. Anything other than 1 is declined or voicemail.
        """
        row = self._owned_row()
        if row is None:
            return _result(False, "wrong_tenant", False, OPERATOR["wrong_tenant"])
        if row.status in {"accepted", "failed"}:
            return _from_record(row, OPERATOR["duplicate"], use_message=True)
        if str(digits or "").strip() == ACCEPT_DIGIT:
            updated = self.store.advance(
                self.settings.tenant_id,
                self.settings.call_sid,
                "accepted",
                answered=True,
                operator_message=OPERATOR["accepted"],
            )
            return _from_record(updated or row, OPERATOR["accepted"])
        return self._fail_open(row, "declined" if str(digits or "").strip() else "voicemail")

    def dial_result(self, dial_status: str) -> dict:
        """Handle the Dial action after ring, busy, fail, or a completed bridge.

        Args:
            dial_status: SignalWire DialCallStatus.

        Returns:
            Structured result. A completed dial counts as answered only after press 1.
        """
        row = self._owned_row()
        if row is None:
            return _result(False, "wrong_tenant", False, OPERATOR["wrong_tenant"])
        if row.status == "accepted":
            message = OPERATOR["accepted"] if dial_status in {"completed", "answered"} else OPERATOR["duplicate"]
            return _from_record(row, message, use_message=True)
        if row.status == "failed":
            return _from_record(row, OPERATOR["duplicate"], use_message=True)
        mapped = _dial_failure(dial_status)
        return self._fail_open(row, mapped)

    def caller_hangup(self) -> dict:
        """Mark the transfer failed when the caller hangs up.

        Args:
            None.

        Returns:
            Structured failed result, or the existing terminal result.
        """
        row = self._owned_row()
        if row is None:
            return _result(False, "wrong_tenant", False, OPERATOR["wrong_tenant"])
        if row.status in {"accepted", "failed"}:
            return _from_record(row, OPERATOR["duplicate"], use_message=True)
        return self._fail_open(row, "caller_hangup")

    def dial_twiml(self) -> str:
        """TwiML that dials the tenant number with a 20 second timeout and whisper.

        Args:
            None.

        Returns:
            Dial TwiML, or hangup when the number is missing.
        """
        number = self._tenant_number()
        if not number:
            return _hangup()
        whisper = f"{CORE_BASE}/whisper"
        action = f"{CORE_BASE}/dial"
        return (
            '<?xml version="1.0" encoding="UTF-8"?><Response>'
            f'<Dial timeout="{RING_TIMEOUT_SECONDS}" action="{action}" method="POST">'
            f'<Number url="{whisper}">{escape(number)}</Number></Dial></Response>'
        )

    def _start_ring(self, reason: str, summary: str) -> dict:
        """Record requested, then ringing, and return the ringing result.

        Args:
            reason: Transfer reason.
            summary: Code-built summary.

        Returns:
            Ringing result. answered stays false until press 1.
        """
        record = TransferRecord(
            tenant_id=self.settings.tenant_id,
            call_sid=self.settings.call_sid,
            status="requested",
            reason=reason,
            summary=summary,
            operator_message=OPERATOR["requested"],
        )
        self.store.request(record)
        ringing = self.store.advance(
            self.settings.tenant_id,
            self.settings.call_sid,
            "ringing",
            operator_message=OPERATOR["ringing"],
        )
        self.last_twiml = self.dial_twiml()
        return _from_record(ringing or record, OPERATOR["ringing"])

    def _fail_before_dial(self, reason: str, summary: str, message: str, failure: str) -> dict:
        """Take a message when the transfer must not dial.

        Args:
            reason: Transfer reason.
            summary: Code-built summary.
            message: Operator message.
            failure: missing_number or after_hours.

        Returns:
            Failed result with saved set from take_message.
        """
        self.store.request(
            TransferRecord(
                tenant_id=self.settings.tenant_id,
                call_sid=self.settings.call_sid,
                status="requested",
                reason=reason,
                summary=summary,
            )
        )
        saved = self._save_message(reason, summary, "")
        failed = self.store.advance(
            self.settings.tenant_id,
            self.settings.call_sid,
            "failed",
            saved=saved,
            failure_reason=failure,
            operator_message=OPERATOR[failure],
        )
        result = _from_record(failed, message)
        result["saved"] = saved
        return result

    def _fail_open(self, row: TransferRecord, failure: str) -> dict:
        """Fail an open transfer and save a callback message.

        Args:
            row: The current ringing or requested row.
            failure: Stable failure reason.

        Returns:
            Failed structured result.
        """
        saved = self._save_message(row.reason, row.summary, row.callback_number)
        updated = self.store.advance(
            self.settings.tenant_id,
            self.settings.call_sid,
            "failed",
            saved=saved,
            answered=False,
            failure_reason=failure,
            operator_message=OPERATOR.get(failure, OPERATOR["failed_dial"]),
        )
        result = _from_record(updated or row, OPERATOR.get(failure, OPERATOR["failed_dial"]))
        result["saved"] = saved
        return result

    def _save_message(self, reason: str, summary: str, callback_number: str) -> bool:
        """Save through the message port when one is wired.

        Args:
            reason: Message reason.
            summary: Code-built summary.
            callback_number: Callback number, which may be empty.

        Returns:
            True when the message was saved.
        """
        if self.messages is None:
            return False
        saved = self.messages.take_message(reason, summary, callback_number)
        return isinstance(saved, dict) and bool(saved.get("saved"))

    def _owned_row(self) -> TransferRecord | None:
        """Load the row for this tenant and call.

        Args:
            None.

        Returns:
            The record, or None when it is missing for this company.
        """
        return self.store.get(self.settings.tenant_id, self.settings.call_sid)

    def _tenant_number(self) -> str:
        """Return the cleaned tenant transfer number from settings.

        Args:
            None.

        Returns:
            E.164-like digits, or empty when unset.
        """
        return clean_number(self.settings.transfer_number)

    def _hours_settings(self) -> dict:
        """Build the settings dict is_open expects.

        Args:
            None.

        Returns:
            open_start, open_end, and open_days. office_open on settings wins in tests
            by using a 24-hour window when office_open is true and days are empty.
        """
        if self.settings.office_open:
            return {"open_days": "1,2,3,4,5,6,7", "open_start": _clock("00:00"), "open_end": _clock("23:59")}
        return {"open_days": "", "open_start": _clock(self.settings.open_start), "open_end": _clock(self.settings.open_end)}


class SimulatedLiveTransfer:
    """TransferPort that completes a live flow in process. No network."""

    def __init__(
        self,
        live: LiveTransfer,
        *,
        outcome: str = "accepted",
        saved: bool = True,
    ) -> None:
        self.live = live
        self.outcome = outcome
        self.saved = saved
        self.messages: list[dict] = []
        self.dials = 0
        if live.messages is None:
            live.messages = self

    def transfer_to_human(self, reason: str, summary: str) -> dict:
        """Start the live transfer and apply the simulated far-end outcome.

        Args:
            reason: Transfer reason.
            summary: Code-built summary.

        Returns:
            Accepted or failed structured result.
        """
        started = self.live.transfer_to_human(reason, summary)
        if started.get("status") != "ringing":
            return started
        self.dials += 1
        if self.outcome == "accepted":
            return self.live.accept("1")
        if self.outcome == "declined":
            return self.live.accept("2")
        if self.outcome == "voicemail":
            return self.live.accept("")
        if self.outcome == "caller_hangup":
            return self.live.caller_hangup()
        return self.live.dial_result(self.outcome)

    def take_message(self, reason: str, summary: str, callback_number: str) -> dict:
        """Record a callback message.

        Args:
            reason: Message reason.
            summary: Code-built summary.
            callback_number: Callback number.

        Returns:
            saved according to the constructor flag.
        """
        row = {"reason": reason, "summary": summary, "callback_number": callback_number, "urgent": True}
        self.messages.append(row)
        if not self.saved:
            return {"ok": False, "saved": False, "status": "save_failed", **row}
        return {"ok": True, "saved": True, "status": "message_taken", **row}


def live_transfer_enabled(env: dict | None = None) -> bool:
    """Return whether the conversation-core live transfer flag is on.

    Args:
        env: Environment mapping. Defaults to os.environ when None.

    Returns:
        True only when RECEPTIONIST_LIVE_TRANSFER is 1.
    """
    import os

    source = env if env is not None else os.environ
    return str(source.get("RECEPTIONIST_LIVE_TRANSFER") or "").strip() == "1"


def _result(answered: bool, status: str, saved: bool, message: str) -> dict:
    """Build a structured transfer result.

    Args:
        answered: Whether a human pressed 1.
        status: Stable status code.
        saved: Whether a callback message was saved.
        message: Operator message, not spoken.

    Returns:
        The result dict.
    """
    return {
        "ok": True,
        "answered": answered,
        "status": status,
        "saved": saved,
        "needs_follow_up": (not answered) and (not saved),
        "operator_message": message,
    }


def _from_record(record: TransferRecord | None, message: str, *, use_message: bool = False) -> dict:
    """Build a structured result from a stored row.

    Args:
        record: Stored transfer row.
        message: Operator message.
        use_message: True to prefer the passed message, used for duplicate webhooks.

    Returns:
        answered, status, saved, and needs_follow_up.
    """
    if record is None:
        return _result(False, "failed", False, message)
    answered = record.status == "accepted" or record.answered
    operator = message if use_message else (record.operator_message or message)
    return {
        "ok": True,
        "answered": answered,
        "status": record.status if record.status != "failed" else (record.failure_reason or "failed"),
        "saved": record.saved,
        "needs_follow_up": (not answered) and (not record.saved) and record.status == "failed",
        "operator_message": operator,
        "summary": record.summary,
        "reason": record.reason,
    }


def _dial_failure(dial_status: str) -> str:
    """Map a DialCallStatus to a stable failure reason.

    Args:
        dial_status: Provider dial status.

    Returns:
        no_answer, busy, failed_dial, or voicemail.
    """
    status = str(dial_status or "").strip().lower()
    if status in {"no-answer", "no_answer"}:
        return "no_answer"
    if status == "busy":
        return "busy"
    if status in {"failed", "canceled", "cancelled"}:
        return "failed_dial"
    return "voicemail"


def _hangup() -> str:
    """Return hangup TwiML.

    Args:
        None.

    Returns:
        A Hangup response.
    """
    return '<?xml version="1.0" encoding="UTF-8"?><Response><Hangup/></Response>'


def _clock(value: str):
    """Parse HH:MM into a time.

    Args:
        value: Clock string.

    Returns:
        A datetime.time.
    """
    from datetime import time

    return time.fromisoformat(value)
