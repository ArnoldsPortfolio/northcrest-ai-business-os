"""Claim pending outbox rows. Uses the worker role, then sets the row's tenant."""

import os
import time

import psycopg
from psycopg.rows import dict_row

from northcrest_worker import briefings, reminders, texting, webhook_checks

BRIEFING_EVERY_SECONDS = 300
TEXTING_EVERY_SECONDS = 60


def drain_once(dsn: str) -> int:
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        rows = conn.execute("SELECT id, tenant_id FROM claim_pending_outbox(%s)", (20,)).fetchall()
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
    last_briefing = 0.0
    last_texting = 0.0
    while True:
        drain_once(dsn)
        if time.monotonic() - last_texting > TEXTING_EVERY_SECONDS:
            last_texting = time.monotonic()
            texting.run_once(dsn)
        if time.monotonic() - last_briefing > BRIEFING_EVERY_SECONDS:
            last_briefing = time.monotonic()
            briefings.run_once(dsn)
            reminders.run_once(dsn)
            webhook_checks.run_once(dsn)
        time.sleep(2)


if __name__ == "__main__":
    main()
