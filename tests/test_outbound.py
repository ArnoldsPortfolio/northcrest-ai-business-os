"""A chat send requires the owner, a confirm, and a recorded grant."""

import pytest
from northcrest_assistant.errors import AssistantForbidden, AssistantRejected
from northcrest_assistant.outbound import OwnerSend


class Book:
    def __init__(self, allowed: bool) -> None:
        self.allowed = allowed

    def granted(self, channel: str, address: str) -> bool:
        return self.allowed and bool(channel) and bool(address)


class Log:
    def __init__(self) -> None:
        self.rows: list[tuple] = []

    def insert(self, body: str, direction: str, channel: str, blocked: bool, block_reason: str) -> str:
        self.rows.append((body, direction, channel, blocked, block_reason))
        return "m1"


def test_unconfirmed_send_writes_nothing() -> None:
    log = Log()
    gate = OwnerSend(Book(True), log)
    with pytest.raises(AssistantRejected):
        gate.confirm("owner", "sms", "+15551212", "Hello", False)
    assert log.rows == []


def test_missing_consent_is_blocked() -> None:
    log = Log()
    result = OwnerSend(Book(False), log).confirm("owner", "sms", "+15551212", "Hello", True)
    assert result["sent"] is False
    assert "Nothing was sent" in result["reason"]
    assert log.rows[0][3] is True
    assert log.rows[0][4] == "no_consent"


def test_a_grant_records_the_send() -> None:
    log = Log()
    result = OwnerSend(Book(True), log).confirm("owner", "sms", "+15551212", "Hello", True)
    assert result["sent"] is True
    assert log.rows[0][3] is False


def test_a_dispatcher_cannot_send() -> None:
    with pytest.raises(AssistantForbidden):
        OwnerSend(Book(True), Log()).confirm("dispatcher", "sms", "+15551212", "Hello", True)
