"""Simulated SignalWire inventory. Used whenever SIGNALWIRE_LIVE_PROVISIONING is off, so nothing is purchased."""

from __future__ import annotations

import uuid

_TOLL_FREE = ("833", "888", "844")


class DryRunNumberProvisioning:
    live = False

    def __init__(self) -> None:
        self.purchased: list[dict] = []

    def search(self, number_type: str, area_code: str) -> list[dict]:
        if number_type == "toll_free":
            prefix = area_code if area_code in _TOLL_FREE else "833"
            return [_offer(prefix, index, "toll_free") for index in range(1, 6)]
        prefix = area_code or "303"
        return [_offer(prefix, index, "local") for index in range(1, 6)]

    def purchase(self, phone_number: str, webhooks: dict[str, str]) -> dict:
        bought = {
            "phone_number": phone_number,
            "sid": f"dry-{uuid.uuid4()}",
            "sms_url": webhooks["sms_url"],
            "voice_url": webhooks["voice_url"],
            "status_url": webhooks["status_url"],
            "dry_run": True,
        }
        self.purchased.append(bought)
        return bought


def _offer(prefix: str, index: int, kind: str) -> dict:
    national = f"{prefix}55501{index:02d}"
    return {
        "phone_number": f"+1{national}",
        "friendly_name": f"({prefix}) 555-01{index:02d}",
        "number_type": kind,
        "region": "CO" if kind == "local" else "",
    }
