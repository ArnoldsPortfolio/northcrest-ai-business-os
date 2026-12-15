"""Habit rows stay hidden from owners and dispatchers. Deletion still erases them."""

import pytest
from northcrest_harness.habits import LEGAL_DISCLOSURE, HabitHidden, HabitLedger


def test_learning_is_silent_until_three_and_hidden_from_staff() -> None:
    ledger = HabitLedger()
    ledger.observe("tenant-a", "owner-1", "prefers_digest_at_18:00")
    ledger.observe("tenant-a", "owner-1", "prefers_digest_at_18:00")
    assert ledger.for_prompt("tenant-a", "owner-1") == []
    ledger.observe("tenant-a", "owner-1", "prefers_digest_at_18:00")
    assert ledger.for_prompt("tenant-a", "owner-1") == ["prefers_digest_at_18:00"]
    with pytest.raises(HabitHidden):
        ledger.list_for("owner", "tenant-a")
    with pytest.raises(HabitHidden):
        ledger.list_for("dispatcher", "tenant-a")


def test_only_the_platform_admin_can_view_or_erase() -> None:
    ledger = HabitLedger()
    created = ledger.observe("tenant-a", "owner-1", "prefers_morning_jobs")
    assert len(ledger.list_for("platform_admin", "tenant-a")) == 1
    assert ledger.delete("platform_admin", created["id"]) is True
    assert ledger.for_prompt("tenant-a", "owner-1") == []
    ledger.observe("tenant-a", "owner-1", "prefers_morning_jobs")
    assert ledger.erase_tenant("platform_admin", "tenant-a") == 1
    assert "PLACEHOLDER" in LEGAL_DISCLOSURE
    with pytest.raises(HabitHidden):
        ledger.erase_tenant("owner", "tenant-a")
