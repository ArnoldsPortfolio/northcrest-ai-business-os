"""In-memory transfer status. Postgres uses the same idempotent rules."""

from __future__ import annotations

from dataclasses import dataclass, replace

TERMINAL = frozenset({"accepted", "failed"})
OPEN = frozenset({"requested", "ringing"})
ALLOWED = OPEN | TERMINAL


@dataclass(frozen=True)
class TransferRecord:
    """One transfer attempt, keyed by call id."""

    tenant_id: str
    call_sid: str
    status: str
    reason: str = ""
    summary: str = ""
    callback_number: str = ""
    answered: bool = False
    saved: bool = False
    failure_reason: str = ""
    operator_message: str = ""


class MemoryTransferStore:
    """Process-local store for tests and the off-path adapter."""

    def __init__(self) -> None:
        self._rows: dict[tuple[str, str], TransferRecord] = {}

    def get(self, tenant_id: str, call_sid: str) -> TransferRecord | None:
        """Return this company's row for the call, if any.

        Args:
            tenant_id: Company id from the verified call.
            call_sid: Provider call id.

        Returns:
            The record, or None when this company has no row.
        """
        return self._rows.get((tenant_id, call_sid))

    def request(self, record: TransferRecord) -> TransferRecord:
        """Insert a requested row, or return the existing row unchanged.

        Args:
            record: The new requested transfer.

        Returns:
            The stored record. A duplicate request does not reset status.
        """
        key = (record.tenant_id, record.call_sid)
        existing = self._rows.get(key)
        if existing is not None:
            return existing
        stored = replace(record, status="requested")
        self._rows[key] = stored
        return stored

    def advance(self, tenant_id: str, call_sid: str, status: str, **fields) -> TransferRecord | None:
        """Move status forward. Terminal rows stay unchanged.

        Args:
            tenant_id: Company id from the verified call.
            call_sid: Provider call id.
            status: requested, ringing, accepted, or failed.
            **fields: answered, saved, failure_reason, operator_message, callback_number.

        Returns:
            The stored record, or None when this company has no row.
        """
        current = self.get(tenant_id, call_sid)
        if current is None:
            return None
        if current.status in TERMINAL:
            return current
        if status not in ALLOWED:
            return current
        if current.status == "ringing" and status == "requested":
            return current
        updated = replace(current, status=status, **_known_fields(fields))
        self._rows[(tenant_id, call_sid)] = updated
        return updated


def _known_fields(fields: dict) -> dict:
    """Keep only record fields that advance() may change.

    Args:
        fields: Proposed updates.

    Returns:
        A dict of allowed field names.
    """
    allowed = {"reason", "summary", "callback_number", "answered", "saved", "failure_reason", "operator_message"}
    return {key: value for key, value in fields.items() if key in allowed}
