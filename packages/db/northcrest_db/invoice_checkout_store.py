"""Store the live Stripe Checkout Session for one invoice. Tenant comes from the session setting."""

from psycopg import Connection


class InvoiceCheckoutStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def lock_invoice(self, invoice_id: str) -> None:
        self._conn.execute("SELECT id FROM invoices WHERE id = %s AND deleted_at IS NULL FOR UPDATE", (invoice_id,))

    def live(self, invoice_id: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT id, invoice_id, generation, stripe_session_id, checkout_url, amount_cents, status, expires_at
            FROM invoice_checkout_sessions
            WHERE invoice_id = %s AND status IN ('creating', 'open')
            """,
            (invoice_id,),
        ).fetchone()
        return dict(row) if row else None

    def next_generation(self, invoice_id: str) -> int:
        row = self._conn.execute(
            "SELECT COALESCE(MAX(generation), 0) + 1 AS n FROM invoice_checkout_sessions WHERE invoice_id = %s",
            (invoice_id,),
        ).fetchone()
        return int(row["n"] if isinstance(row, dict) else row[0])

    def begin(self, invoice_id: str, generation: int, amount_cents: int) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO invoice_checkout_sessions (tenant_id, invoice_id, generation, amount_cents, status)
            VALUES (app_tenant(), %s, %s, %s, 'creating')
            RETURNING id, invoice_id, generation, stripe_session_id, checkout_url, amount_cents, status, expires_at
            """,
            (invoice_id, generation, amount_cents),
        ).fetchone()
        return dict(row)

    def remember_open(self, row_id: str, session_id: str, url: str, expires_at) -> None:
        self._conn.execute(
            """
            UPDATE invoice_checkout_sessions
              SET stripe_session_id = %s, checkout_url = %s, status = 'open', expires_at = %s
              WHERE id = %s
            """,
            (session_id, url, expires_at, row_id),
        )

    def mark(self, row_id: str, status: str) -> None:
        self._conn.execute("UPDATE invoice_checkout_sessions SET status = %s WHERE id = %s", (status, row_id))
