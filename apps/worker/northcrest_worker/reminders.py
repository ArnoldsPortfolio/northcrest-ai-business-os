"""Send due appointment reminders for every company. Safe to run often. No model call."""

import logging
import time
from datetime import datetime, timezone

import psycopg
from northcrest_adapters.signalwire_sms import MockSms, SignalWireSms
from northcrest_db.automation_store import AutomationStore
from northcrest_db.intake_store import IntakeStore
from northcrest_db.pilot_usage import PilotUsage
from northcrest_observability.recorder import ObservabilityRecorder
from northcrest_sales.reminders import ReminderService
from psycopg.rows import dict_row

logger = logging.getLogger("northcrest.worker")


def run_once(dsn: str, now: datetime | None = None, provider=None) -> int:
    """Returns how many reminder texts were sent. One company failing never blocks the rest."""
    started = time.monotonic()
    now = now or datetime.now(timezone.utc)
    sender = provider if provider is not None else (SignalWireSms.from_env() or MockSms())
    sent = 0
    held = 0
    failed = 0
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        tenants = conn.execute("SELECT tenant_id FROM automation_tenants()").fetchall()
        conn.commit()
        for tenant in tenants:
            one_sent, one_held, one_failed = _one(conn, str(tenant["tenant_id"]), now, sender)
            sent += one_sent
            held += one_held
            failed += one_failed
    _record(dsn, started, sent, held, failed, len(tenants))
    return sent


def _one(conn, tenant_id: str, now: datetime, sender) -> tuple[int, int, int]:
    try:
        with conn.transaction():
            conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
            service = ReminderService(AutomationStore(conn), IntakeStore(conn), sender, PilotUsage(conn), now=lambda: now)
            result = service.run()
            return int(result.get("sent") or 0), int(result.get("held") or 0), 0
    except Exception:
        logger.exception("appointment reminder failed for tenant %s", tenant_id)
        return 0, 0, 1


def _record(dsn: str, started: float, sent: int, held: int, failed: int, tenants: int) -> None:
    status = "failed" if failed else "ok"
    duration_ms = int((time.monotonic() - started) * 1000)
    summary = {"sent": sent, "held": held, "failed": failed, "tenants": tenants}
    ObservabilityRecorder(dsn).run("scheduler", "appointment_reminders", status, duration_ms, summary, "Appointment reminder run")
    ObservabilityRecorder(dsn).prune()
