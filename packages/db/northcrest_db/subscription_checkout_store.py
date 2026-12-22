"""One live subscription Checkout Session per company. The platform role writes these rows."""

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row


class SubscriptionCheckoutStore:
    def __init__(self, platform_dsn: str) -> None:
        self._dsn = platform_dsn

    @contextmanager
    def locked(self, tenant_id: str) -> Iterator["SubscriptionCheckoutStore"]:
        with psycopg.connect(self._dsn, row_factory=dict_row) as conn:
            conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"sub-checkout:{tenant_id}",))
            self._conn = conn
            try:
                yield self
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                self._conn = None

    def live(self, tenant_id: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT id, tenant_id, generation, plan_tier, stripe_session_id, checkout_url, status, expires_at
            FROM subscription_checkout_sessions
            WHERE tenant_id = %s::uuid AND status IN ('creating', 'open')
            """,
            (tenant_id,),
        ).fetchone()
        return dict(row) if row else None

    def next_generation(self, tenant_id: str) -> int:
        row = self._conn.execute(
            "SELECT COALESCE(MAX(generation), 0) + 1 AS n FROM subscription_checkout_sessions WHERE tenant_id = %s::uuid",
            (tenant_id,),
        ).fetchone()
        return int(row["n"])

    def begin(self, tenant_id: str, generation: int, plan_tier: str) -> dict:
        row = self._conn.execute(
            """
            INSERT INTO subscription_checkout_sessions (tenant_id, generation, plan_tier, status)
            VALUES (%s::uuid, %s, %s, 'creating')
            RETURNING id, tenant_id, generation, plan_tier, stripe_session_id, checkout_url, status, expires_at
            """,
            (tenant_id, generation, plan_tier),
        ).fetchone()
        return dict(row)

    def remember_open(self, row_id: str, session_id: str, url: str, expires_at) -> None:
        self._conn.execute(
            """
            UPDATE subscription_checkout_sessions
              SET stripe_session_id = %s, checkout_url = %s, status = 'open', expires_at = %s
              WHERE id = %s
            """,
            (session_id, url, expires_at, row_id),
        )

    def mark(self, row_id: str, status: str) -> None:
        self._conn.execute("UPDATE subscription_checkout_sessions SET status = %s WHERE id = %s", (status, row_id))
