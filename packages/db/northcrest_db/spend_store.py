"""Marketing spend rows for the session tenant."""

from datetime import date
from decimal import Decimal

from psycopg import Connection
from psycopg.errors import UniqueViolation


class SpendStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def add(self, channel: str, campaign: str, spent_on: date, amount: Decimal, note: str, external_id: str, actor: str) -> dict:
        existing = self._by_external(external_id)
        if existing:
            return existing
        try:
            with self._conn.transaction():
                row = self._conn.execute(
                    """
                    INSERT INTO marketing_spend (
                      tenant_id, channel, campaign, spent_on, amount, note, origin, external_id, created_by
                    )
                    VALUES (
                      app_tenant(), %(channel)s, %(campaign)s, %(day)s, %(amount)s, %(note)s, 'manual',
                      NULLIF(%(external)s, ''), %(actor)s
                    )
                    RETURNING id, channel, campaign, spent_on, amount
                    """,
                    {
                        "channel": channel.strip().lower(),
                        "campaign": campaign.strip().lower(),
                        "day": spent_on,
                        "amount": amount,
                        "note": note,
                        "external": external_id,
                        "actor": actor,
                    },
                ).fetchone()
        except UniqueViolation:
            found = self._by_external(external_id)
            if found:
                return found
            raise
        return dict(row)

    def between(self, start: date | None, end: date | None) -> list[dict]:
        return [
            dict(row)
            for row in self._conn.execute(
                """
                SELECT id, channel, campaign, spent_on, amount, note
                FROM marketing_spend
                WHERE deleted_at IS NULL
                  AND (%(start)s::date IS NULL OR spent_on >= %(start)s)
                  AND (%(end)s::date IS NULL OR spent_on <= %(end)s)
                ORDER BY spent_on DESC
                """,
                {"start": start, "end": end},
            ).fetchall()
        ]

    def leads(self) -> list[dict]:
        return [
            dict(row)
            for row in self._conn.execute(
                """
                SELECT l.id, l.contact_id, l.source, l.campaign, l.stage, l.created_at, l.contacted_at,
                  COALESCE((
                    SELECT SUM(total_amount - balance_amount)
                    FROM invoices
                    WHERE contact_id = l.contact_id AND deleted_at IS NULL
                  ), 0) AS collected
                FROM leads l
                WHERE l.deleted_at IS NULL
                """
            ).fetchall()
        ]

    def _by_external(self, external_id: str) -> dict | None:
        if not external_id:
            return None
        row = self._conn.execute(
            """
            SELECT id, channel, campaign, spent_on, amount
            FROM marketing_spend
            WHERE external_id = %(external)s AND deleted_at IS NULL
            """,
            {"external": external_id},
        ).fetchone()
        return dict(row) if row else None
