"""SignalWire live transfer adapter. TwiML Dial only. No audio-bridge dependency."""

from __future__ import annotations

from northcrest_sales.receptionist.live_transfer import LiveTransfer, LiveTransferSettings, live_transfer_enabled
from northcrest_sales.voice import clean_number


class SignalWireLiveTransfer:
    """TransferPort and CallControlPort helper for conversation-core transfers."""

    def __init__(self, live: LiveTransfer) -> None:
        self._live = live

    def transfer_to_human(self, reason: str, summary: str) -> dict:
        """Start the tenant transfer. The model cannot supply the number.

        Args:
            reason: Transfer reason.
            summary: Code-built summary.

        Returns:
            Structured answered, status, and saved fields.
        """
        return self._live.transfer_to_human(reason, summary)

    def take_message(self, reason: str, summary: str, callback_number: str) -> dict:
        """Save a callback message.

        Args:
            reason: Message reason.
            summary: Code-built summary.
            callback_number: Callback number.

        Returns:
            saved true or false.
        """
        return self._live.take_message(reason, summary, callback_number)

    def transfer(self, call_sid: str, number: str) -> None:
        """CallControlPort.transfer. Refuses a number that is not the tenant setting.

        Args:
            call_sid: Provider call id. Must match the settings call.
            number: Proposed number. Ignored unless it matches voice_settings.

        Returns:
            None. A mismatched number does not dial.
        """
        if call_sid != self._live.settings.call_sid:
            return
        tenant_number = clean_number(self._live.settings.transfer_number)
        if clean_number(number) != tenant_number or not tenant_number:
            return
        self._live.transfer_to_human("call_control", "unknown")

    def hangup(self, call_sid: str) -> None:
        """Mark caller hangup for this call.

        Args:
            call_sid: Provider call id.

        Returns:
            None.
        """
        if call_sid != self._live.settings.call_sid:
            return
        self._live.caller_hangup()

    def failover(self, call_sid: str) -> None:
        """Fail the transfer and take a message.

        Args:
            call_sid: Provider call id.

        Returns:
            None.
        """
        if call_sid != self._live.settings.call_sid:
            return
        self._live.dial_result("failed")

    def dial_twiml(self) -> str:
        """Return Dial TwiML for the tenant number.

        Args:
            None.

        Returns:
            Dial TwiML or hangup.
        """
        return self._live.dial_twiml()


def build_live_transfer(settings: LiveTransferSettings, store=None, messages=None) -> SignalWireLiveTransfer | None:
    """Build the adapter only when the live flag is on.

    Args:
        settings: Tenant settings from the verified call.
        store: Transfer status store.
        messages: Message port.

    Returns:
        The adapter, or None when RECEPTIONIST_LIVE_TRANSFER is not 1.
    """
    if not live_transfer_enabled() or not settings.enabled:
        return None
    live = LiveTransfer(settings, store=store, messages=messages)
    return SignalWireLiveTransfer(live)
