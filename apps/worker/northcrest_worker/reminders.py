"""Send due appointment reminders for every company. Safe to run often. No model call."""

import logging
from datetime import datetime, timezone

import psycopg
from northcrest_adapters.signalwire_sms import MockSms, SignalWireSms
from northcrest_db.automation_store import AutomationStore
from northcrest_db.intake_store import IntakeStore
from northcrest_db.pilot_usage import PilotUsage
from northcrest_sales.reminders import ReminderService
from psycopg.rows import dict_row

logger = logging.getLogger("northcrest.worker")


def run_once(dsn: str, now: datetime | None = None, provider=None) -> int:
    """Returns how many reminder texts were sent. One company failing never blocks the rest."""
    now = now or datetime.now(timezone.utc)
    sender = provider if provider is not None else (SignalWireSms.from_env() or MockSms())
    sent = 0
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        tenants = conn.execute("SELECT tenant_id FROM automation_tenants()").fetchall()
        conn.commit()
        for tenant in tenants:
            sent += _one(conn, str(tenant["tenant_id"]), now, sender)
    return sent


def _one(conn, tenant_id: str, now: datetime, sender) -> int:
    try:
        with conn.transaction():
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            service = ReminderService(AutomationStore(conn), IntakeStore(conn), sender, PilotUsage(conn), now=lambda: now)
            result = service.run()
            return int(result.get("sent") or 0)
    except Exception:
        logger.exception("appointment reminder failed for tenant %s", tenant_id)
        return 0
