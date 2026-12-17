"""Write each company's morning and end-of-day briefing once its local time arrives. Safe to run often."""

import logging
from datetime import datetime, timezone

import psycopg
from northcrest_adapters.briefing_email import send_unsent
from northcrest_adapters.briefing_store import ensure_briefing
from northcrest_adapters.email_smtp import SmtpMailer
from psycopg.rows import dict_row

logger = logging.getLogger("northcrest.worker")


def run_once(dsn: str, now: datetime | None = None, mailer=None) -> int:
    """Returns how many companies got a new briefing. One company failing never blocks the rest."""
    now = now or datetime.now(timezone.utc)
    made = 0
    mailer = mailer if mailer is not None else SmtpMailer.from_env()
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        tenants = conn.execute("SELECT tenant_id, timezone FROM briefing_tenants()").fetchall()
        conn.commit()
        for tenant in tenants:
            try:
                with conn.transaction():
                    conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant["tenant_id"]),))
                    before = conn.execute("SELECT count(*) AS n FROM briefings").fetchone()["n"]
                    ensure_briefing(conn, now, str(tenant["timezone"]))
                    made += conn.execute("SELECT count(*) AS n FROM briefings").fetchone()["n"] - before
                    send_unsent(conn, mailer, now)
            except Exception:
                logger.exception("briefing failed for tenant %s", tenant["tenant_id"])
    return made
