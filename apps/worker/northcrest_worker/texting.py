"""Send due automatic texts for every company: delayed first replies, visit confirmations, follow-ups, and anything held for quiet hours.
Safe to run often. No model call. One company failing never blocks the rest."""

import logging
from datetime import datetime, timezone

import psycopg
from northcrest_adapters.signalwire_sms import MockSms, SignalWireSms
from northcrest_db.intake_store import IntakeStore
from northcrest_db.pilot_usage import PilotUsage
from northcrest_sales.texting import TextingService
from psycopg.rows import dict_row

logger = logging.getLogger("northcrest.worker")


def run_once(dsn: str, now: datetime | None = None, provider=None) -> int:
    """Returns how many texts were sent."""
    now = now or datetime.now(timezone.utc)
    sender = provider if provider is not None else (SignalWireSms.from_env() or MockSms())
    sent = 0
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        tenants = conn.execute("SELECT tenant_id FROM automation_tenants()").fetchall()
        conn.commit()
        for tenant in tenants:
            try:
                with conn.transaction():
                    conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant["tenant_id"]),))
                    service = TextingService(IntakeStore(conn), sender, now=lambda: now, pilot=PilotUsage(conn))
                    sent += int(service.run_due()["sent"])
            except Exception:
                logger.exception("automatic texts failed for tenant %s", tenant["tenant_id"])
    return sent
