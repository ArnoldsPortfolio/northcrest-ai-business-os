"""Remember Stripe event ids so a retry does not apply the same delivery twice."""

import psycopg


class StripeEventLog:
    def __init__(self, platform_dsn: str) -> None:
        self._dsn = platform_dsn

    def claim(self, event_id: str, event_type: str) -> bool:
        """True the first time this event id is seen."""
        with psycopg.connect(self._dsn) as conn:
            row = conn.execute(
                """
                INSERT INTO stripe_events (event_id, event_type)
                VALUES (%s, %s)
                ON CONFLICT (event_id) DO NOTHING
                RETURNING event_id
                """,
                (event_id, (event_type or "unknown")[:120]),
            ).fetchone()
            conn.commit()
        return row is not None

    def finish(self, event_id: str, result: str) -> None:
        with psycopg.connect(self._dsn) as conn:
            conn.execute(
                "UPDATE stripe_events SET result = %s WHERE event_id = %s",
                ((result or "")[:40], event_id),
            )
            conn.commit()

    def release(self, event_id: str) -> None:
        """Drop a claim when handling failed, so Stripe's retry can run."""
        with psycopg.connect(self._dsn) as conn:
            conn.execute("DELETE FROM stripe_events WHERE event_id = %s", (event_id,))
            conn.commit()
