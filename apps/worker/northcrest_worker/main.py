"""Claim pending outbox rows. Uses the worker role, then sets the row's tenant."""

import os
import time

import psycopg
from psycopg.rows import dict_row


def drain_once(dsn: str) -> int:
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        rows = conn.execute(
            """
            SELECT id, tenant_id
            FROM outbox
            WHERE status = 'pending' AND available_at <= now() AND deleted_at IS NULL
            ORDER BY available_at
            FOR UPDATE SKIP LOCKED
            LIMIT 20
            """
        ).fetchall()
        for row in rows:
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(row["tenant_id"]),))
            conn.execute(
                "UPDATE outbox SET status = 'sent', attempts = attempts + 1 WHERE id = %s",
                (row["id"],),
            )
        conn.commit()
        return len(rows)


def main() -> None:
    dsn = os.environ["DATABASE_URL_WORKER"]
    while True:
        drain_once(dsn)
        time.sleep(2)


if __name__ == "__main__":
    main()
