"""Code-built transfer summary. Unknown slots are named unknown, never guessed."""

from __future__ import annotations

from northcrest_sales.receptionist.slots import CallerSlots

SUMMARY_FIELDS = (
    ("caller_name", "Name"),
    ("callback_phone", "Callback"),
    ("street_address", "Address"),
    ("problem_summary", "Problem"),
    ("trade", "Trade"),
    ("urgency", "Urgency"),
)


class TransferSummary:
    """Builds the short human summary from collected slots."""

    def build(self, slots: CallerSlots, reason: str = "") -> str:
        """Return a summary that names every field, using unknown when empty.

        Args:
            slots: Details collected from the caller on this call.
            reason: Why the call is being transferred.

        Returns:
            A single summary string. Missing fields are the word unknown.
        """
        parts = [f"Reason: {_known(reason)}"]
        for slot, label in SUMMARY_FIELDS:
            value = slots.get(slot) if slots.filled(slot) else ""
            parts.append(f"{label}: {_known(value)}")
        return ". ".join(parts)


def _known(value: str) -> str:
    """Return the collected value, or unknown when it is empty.

    Args:
        value: A collected slot or reason.

    Returns:
        The stripped value, or unknown.
    """
    text = str(value or "").strip()
    return text if text else "unknown"
