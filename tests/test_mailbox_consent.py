"""Mailbox reads require that person's opt-in and stop when they revoke it."""

from northcrest_harness.mailbox import MailboxGrants, MockMailbox


def test_no_opt_in_returns_nothing() -> None:
    grants = MailboxGrants()
    assert MockMailbox(grants).read("tenant-a", "user-1") == []


def test_opt_in_then_revocation() -> None:
    grants = MailboxGrants()
    mailbox = MockMailbox(grants)
    grants.opt_in("tenant-a", "user-1")
    messages = mailbox.read("tenant-a", "user-1")
    assert messages[0]["mocked"] is True
    assert messages[0]["provider"] == "mock"
    assert mailbox.read("tenant-b", "user-1") == []
    grants.revoke("tenant-a", "user-1")
    assert mailbox.read("tenant-a", "user-1") == []
