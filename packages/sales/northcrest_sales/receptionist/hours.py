"""Office-hours gate for conversation-core transfers. Matches the live Gather rule."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from northcrest_sales.voice import is_open


@dataclass(frozen=True)
class HoursDecision:
    """Whether a transfer may dial, and the operator message for that choice."""

    may_dial: bool
    urgent: bool
    office_open: bool
    operator_message: str


class HoursGate:
    """Applies the existing receptionist hours rule to a transfer."""

    def decide(
        self,
        *,
        now: datetime,
        zone: str,
        settings: dict,
        urgent: bool,
        transfer_number: str,
    ) -> HoursDecision:
        """Decide whether this transfer may dial the tenant number.

        Args:
            now: Current time, timezone-aware.
            zone: Company time zone from the tenant row.
            settings: voice_settings for this company, including open days and hours.
            urgent: True for an emergency. Emergencies may dial at any hour.
            transfer_number: The tenant transfer number from voice_settings.

        Returns:
            A decision. After hours, a non-urgent transfer does not dial.
            A missing number never dials. The operator message is not spoken.
        """
        office_open = is_open(now, zone, settings)
        number = str(transfer_number or "").strip()
        if not number:
            return HoursDecision(False, urgent, office_open, "No transfer number is saved for this company, so the call is not dialed.")
        if office_open or urgent:
            return HoursDecision(True, urgent, office_open, "The office is open, or this is an emergency, so the transfer may dial.")
        return HoursDecision(
            False,
            urgent,
            office_open,
            "The office is closed and this is not an emergency, so the receptionist takes a message instead of dialing.",
        )
