"""The personal assistant turn on the shared loop is read-only."""

import pytest
from northcrest_harness.assistant_turn import run_assistant
from northcrest_harness.errors import HarnessRefused
from northcrest_harness.session import StaffSession

_SESSION = StaffSession("tenant-summit", "owner", "user-1")


class _Read:
    def __init__(self, value: str) -> None:
        self.seen: list[dict] = []
        self.value = value

    def read(self, arguments: dict) -> str:
        self.seen.append(arguments)
        return self.value


class _AssistantModel:
    def next_action(self, message: str, observations: tuple[str, ...]) -> dict:
        _ = message
        if observations:
            return {"type": "final", "text": f"You have {observations[0]} open leads."}
        return {"type": "tool", "name": "fleet_counts", "arguments": {}}


class _GreedyModel:
    def next_action(self, message: str, observations: tuple[str, ...]) -> dict:
        _ = (message, observations)
        return {"type": "tool", "name": "send_sms", "arguments": {}}


def test_personal_assistant_reads_counts_and_cannot_send() -> None:
    counts = _Read("4")
    result = run_assistant({"text": "how many leads"}, _SESSION, _AssistantModel(), {"fleet_counts": counts})
    assert result.status == "succeeded"
    assert result.output["reply"] == "You have 4 open leads."
    with pytest.raises(HarnessRefused):
        run_assistant({"text": "text the customer"}, _SESSION, _GreedyModel(), {"fleet_counts": counts})
