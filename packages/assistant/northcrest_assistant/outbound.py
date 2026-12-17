"""Owner-confirmed outbound. Consent is checked before any row is written as sent."""

from northcrest_core.consent import CHANNELS

from northcrest_assistant.errors import AssistantForbidden, AssistantRejected

_CHANNELS = frozenset({"sms", "email", "voice"})


class ConsentBook:
    def granted(self, channel: str, address: str) -> bool: ...


class MessageLog:
    def insert(self, body: str, direction: str, channel: str, blocked: bool, block_reason: str) -> str: ...


class OwnerSend:
    """One confirmed send. A missing confirm never touches the log."""

    def __init__(self, records: ConsentBook, messages: MessageLog) -> None:
        self._records = records
        self._messages = messages

    def confirm(self, role: str, channel: str, address: str, body: str, confirmed: bool) -> dict:
        if role != "owner":
            raise AssistantForbidden("Only the owner can send from a chat")
        if not confirmed:
            raise AssistantRejected("Confirm the send before anything goes out")
        cleaned = (body or "").strip()
        target = (address or "").strip()
        if channel not in _CHANNELS or channel not in CHANNELS:
            raise AssistantRejected("Channel must be sms, email, or voice")
        if not cleaned or not target:
            raise AssistantRejected("A message and an address are required")
        allowed = self._records.granted(channel, target)
        if not allowed:
            self._messages.insert(cleaned, "outbound", channel, True, "no_consent")
            return {"sent": False, "reason": "No consent is recorded for that channel. Nothing was sent."}
        self._messages.insert(cleaned, "outbound", channel, False, "")
        return {"sent": True, "reason": "Sent after the consent check."}

    def log_own(self, body: str) -> None:
        """Mail to the owner's own address. No consent is needed, but the send is still logged."""
        self._messages.insert(body.strip(), "outbound", "email", False, "")
