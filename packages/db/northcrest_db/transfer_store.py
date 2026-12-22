"""Postgres transfer status. Row-level security hides other companies' calls."""

from northcrest_sales.receptionist.transfer_store import TERMINAL, TransferRecord
from psycopg import Connection


class TransferStore:
    """Idempotent requested/ringing/accepted/failed rows keyed by call id."""

    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def get(self, tenant_id: str, call_sid: str) -> TransferRecord | None:
        """Return this company's transfer row.

        Args:
            tenant_id: Ignored. The company comes from app_tenant().
            call_sid: Provider call id.

        Returns:
            The record, or None when this company has no row.
        """
        del tenant_id
        row = self._conn.execute(
            "SELECT tenant_id, call_sid, status, reason, summary, callback_number, answered, saved, failure_reason, operator_message "
            "FROM receptionist_call_transfers WHERE call_sid = %s",
            (call_sid,),
        ).fetchone()
        return _record(row) if row else None

    def request(self, record: TransferRecord) -> TransferRecord:
        """Insert a requested row once per call id.

        Args:
            record: The new transfer. tenant_id on the record is not trusted;
                the insert uses app_tenant().

        Returns:
            The stored row. A duplicate insert returns the existing row.
        """
        self._conn.execute(
            """
            INSERT INTO receptionist_call_transfers
              (tenant_id, call_sid, status, reason, summary, callback_number, operator_message)
            VALUES (app_tenant(), %s, 'requested', %s, %s, %s, %s)
            ON CONFLICT (call_sid) DO NOTHING
            """,
            (record.call_sid, record.reason, record.summary, record.callback_number, record.operator_message),
        )
        stored = self.get("", record.call_sid)
        return stored or record

    def advance(self, tenant_id: str, call_sid: str, status: str, **fields) -> TransferRecord | None:
        """Move an open row forward. Terminal rows stay unchanged.

        Args:
            tenant_id: Ignored. The company comes from app_tenant().
            call_sid: Provider call id.
            status: ringing, accepted, or failed.
            **fields: answered, saved, failure_reason, operator_message, callback_number.

        Returns:
            The stored row, or None when this company has no row.
        """
        del tenant_id
        current = self.get("", call_sid)
        if current is None:
            return None
        if current.status in TERMINAL:
            return current
        self._conn.execute(
            """
            UPDATE receptionist_call_transfers
            SET status = %s,
                answered = %s,
                saved = %s,
                failure_reason = %s,
                operator_message = %s,
                callback_number = %s,
                updated_at = now()
            WHERE call_sid = %s AND status NOT IN ('accepted', 'failed')
            """,
            (
                status,
                bool(fields.get("answered", current.answered)),
                bool(fields.get("saved", current.saved)),
                str(fields.get("failure_reason", current.failure_reason) or ""),
                str(fields.get("operator_message", current.operator_message) or ""),
                str(fields.get("callback_number", current.callback_number) or ""),
                call_sid,
            ),
        )
        return self.get("", call_sid)


def _record(row: dict) -> TransferRecord:
    """Map a database row to a TransferRecord.

    Args:
        row: Dict row from receptionist_call_transfers.

    Returns:
        The typed record.
    """
    return TransferRecord(
        tenant_id=str(row["tenant_id"]),
        call_sid=str(row["call_sid"]),
        status=str(row["status"]),
        reason=str(row.get("reason") or ""),
        summary=str(row.get("summary") or ""),
        callback_number=str(row.get("callback_number") or ""),
        answered=bool(row.get("answered")),
        saved=bool(row.get("saved")),
        failure_reason=str(row.get("failure_reason") or ""),
        operator_message=str(row.get("operator_message") or ""),
    )
