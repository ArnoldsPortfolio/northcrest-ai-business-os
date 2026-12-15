"""The voice receptionist confirms a slot and cannot charge."""

import pytest
from northcrest_harness.errors import HarnessRefused
from northcrest_harness.session import StaffSession
from northcrest_workflows.flows.voice import run_voice

_SESSION = StaffSession("tenant-summit", "owner", "user-1")


class _Read:
    def __init__(self, value: str) -> None:
        self.value = value
        self.seen: list[dict] = []

    def read(self, arguments: dict) -> str:
        self.seen.append(arguments)
        return self.value


class _VoiceModel:
    def next_action(self, message: str, observations: tuple[str, ...]) -> dict:
        _ = message
        if not observations:
            return {"type": "tool", "name": "confirm_slot", "arguments": {"slot": "slot-1"}}
        return {"type": "final", "text": "I repeated slot-1. I have not booked it."}


class _GreedyModel:
    def next_action(self, message: str, observations: tuple[str, ...]) -> dict:
        _ = (message, observations)
        return {"type": "tool", "name": "PaymentsPort", "arguments": {}}


def test_voice_confirms_a_slot_without_booking() -> None:
    confirm = _Read("confirmed slot-1")
    result = run_voice(
        {"text": "Tuesday at 9"},
        _SESSION,
        _VoiceModel(),
        {"confirm_slot": confirm, "snapshot": _Read("open 8 to 5")},
    )
    assert result.status == "succeeded"
    assert confirm.seen == [{"slot": "slot-1"}]
    assert "not booked" in result.output["reply"].lower()


def test_voice_cannot_call_payments() -> None:
    with pytest.raises(HarnessRefused):
        run_voice({"text": "charge the card"}, _SESSION, _GreedyModel(), {})
