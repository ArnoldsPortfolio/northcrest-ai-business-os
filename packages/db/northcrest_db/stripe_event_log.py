"""Remember Stripe event ids so a retry does not apply the same delivery twice."""

from dataclasses import dataclass

import psycopg

# A handler that dies without finish() leaves status processing. After this lease another worker may retry.
STALE_AFTER_SECONDS = 60


@dataclass(frozen=True)
class EventClaim:
    """The outcome of trying to own one Stripe event id."""

    state: str
    token: str = ""

    @property
    def owned(self) -> bool:
        return self.state == "claimed"


class StripeEventLog:
    def __init__(self, platform_dsn: str) -> None:
        self._dsn = platform_dsn

    def claim(self, event_id: str, event_type: str) -> EventClaim:
        """Own this event, or report that it is done or still being processed."""
        with psycopg.connect(self._dsn) as conn:
            inserted = conn.execute(
                """
                INSERT INTO stripe_events (event_id, event_type, status, claimed_at)
                VALUES (%s, %s, 'processing', now())
                ON CONFLICT (event_id) DO NOTHING
                RETURNING claimed_at::text
                """,
                (event_id, (event_type or "unknown")[:120]),
            ).fetchone()
            if inserted is not None:
                conn.commit()
                return EventClaim("claimed", str(inserted[0]))
            reclaimed = conn.execute(
                """
                UPDATE stripe_events
                  SET status = 'processing',
                      claimed_at = now(),
                      event_type = %s,
                      result = ''
                  WHERE event_id = %s
                    AND (
                      status = 'failed'
                      OR (status = 'processing' AND claimed_at <= now() - (%s * interval '1 second'))
                    )
                RETURNING claimed_at::text
                """,
                ((event_type or "unknown")[:120], event_id, STALE_AFTER_SECONDS),
            ).fetchone()
            if reclaimed is not None:
                conn.commit()
                return EventClaim("claimed", str(reclaimed[0]))
            row = conn.execute("SELECT status FROM stripe_events WHERE event_id = %s", (event_id,)).fetchone()
            conn.commit()
        if row is not None and row[0] == "done":
            return EventClaim("done")
        return EventClaim("busy")

    def finish(self, event_id: str, result: str, token: str) -> None:
        with psycopg.connect(self._dsn) as conn:
            conn.execute(
                """
                UPDATE stripe_events
                  SET status = 'done', result = %s, finished_at = now()
                  WHERE event_id = %s AND status = 'processing' AND claimed_at = %s::timestamptz
                """,
                ((result or "")[:40], event_id, token),
            )
            conn.commit()

    def release(self, event_id: str, token: str) -> None:
        """Mark handling failed so Stripe's retry can run without waiting for the lease."""
        with psycopg.connect(self._dsn) as conn:
            conn.execute(
                """
                UPDATE stripe_events
                  SET status = 'failed'
                  WHERE event_id = %s AND status = 'processing' AND claimed_at = %s::timestamptz
                """,
                (event_id, token),
            )
            conn.commit()
