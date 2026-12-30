"""Postgres adapters for book_and_triage, built on tables the repo already has: appointments (its exclusion constraint makes a hold all-or-nothing),
technicians, service_areas, events, tenant settings, and the booking_reminders queue from migration 0079.

Gaps, on purpose: slots are generated (four two-hour windows a day for the next week, read in UTC) because there is no availability table;
every technician serves every service area (zones matter to dispatch, not booking); a license is the `licenses` column or a legacy `license:<name>` skill; fees come from the
`fees` setting or the defaults below; a fee or a payer record is saved as an event until invoices can take them.
"""

from datetime import datetime, timedelta

from northcrest_db.repositories import EventRepository
from psycopg import Connection, errors

WINDOWS = (8, 10, 13, 15)
DAYS = 7
DEFAULT_FEES = {"trip": 89, "diagnostic": 129, "no_show": 75, "late_cancel": 75}


def _slot(tech: str, start: datetime) -> dict:
    return {"id": f"{tech}|{start.isoformat()}", "tech": tech, "start": start.isoformat()}


def _parse(slot_id: str) -> tuple[str, datetime]:
    tech, _, start = slot_id.partition("|")
    return tech, datetime.fromisoformat(start)


class PgCalendar:
    def __init__(self, conn: Connection, clock) -> None:
        self._conn, self._clock = conn, clock

    def offer(self, tech_ids: list[str], limit: int) -> list[dict]:
        now = self._clock.now()
        found: list[dict] = []
        for day in range(1, DAYS + 1):
            for hour in WINDOWS:
                start = (now + timedelta(days=day)).replace(hour=hour, minute=0, second=0, microsecond=0)
                found += [_slot(t, start) for t in tech_ids if self._free(t, start, now)]
        return sorted(found, key=lambda s: (s["start"], s["tech"]))[:limit]

    def _free(self, tech: str, start: datetime, now: datetime) -> bool:
        row = self._conn.execute(
            """
            SELECT 1 FROM appointments WHERE technician_id = %(t)s AND deleted_at IS NULL AND status IN ('held', 'booked', 'in_progress')
              AND (status <> 'held' OR hold_until > %(now)s) AND tstzrange(starts_at, ends_at, '[)') && tstzrange(%(s)s, %(e)s, '[)') LIMIT 1
            """,
            {"t": tech, "s": start, "e": start + timedelta(hours=2), "now": now},
        ).fetchone()
        return row is None

    def hold(self, slot_id: str, run_id: str, until: datetime) -> bool:
        tech, start = _parse(slot_id)
        self._conn.execute(
            "UPDATE appointments SET status = 'cancelled' WHERE technician_id = %(t)s AND status = 'held' AND hold_until <= %(now)s",
            {"t": tech, "now": self._clock.now()},
        )
        mine = self._conn.execute(
            "SELECT 1 FROM appointments WHERE technician_id = %(t)s AND starts_at = %(s)s AND hold_run_id = %(r)s AND status IN ('held', 'booked')",
            {"t": tech, "s": start, "r": run_id},
        ).fetchone()
        if mine:
            return True
        try:
            with self._conn.transaction():
                self._conn.execute(
                    "INSERT INTO appointments (tenant_id, technician_id, starts_at, ends_at, status, title, hold_until, hold_run_id) "
                    "VALUES (app_tenant(), %(t)s, %(s)s, %(e)s, 'held', 'Booking on hold', %(u)s, %(r)s)",
                    {"t": tech, "s": start, "e": start + timedelta(hours=2), "u": until, "r": run_id},
                )
        except errors.ExclusionViolation:
            return False
        return True

    def release(self, slot_id: str, run_id: str) -> None:
        tech, start = _parse(slot_id)
        self._conn.execute(
            "UPDATE appointments SET status = 'cancelled' WHERE technician_id = %(t)s AND starts_at = %(s)s AND hold_run_id = %(r)s AND status = 'held'",
            {"t": tech, "s": start, "r": run_id},
        )

    def book(self, slot_id: str, run_id: str) -> None:
        tech, start = _parse(slot_id)
        self._conn.execute(
            "UPDATE appointments SET status = 'booked', hold_until = NULL, title = 'Booked' WHERE technician_id = %(t)s AND starts_at = %(s)s "
            "AND hold_run_id = %(r)s AND status = 'held'",
            {"t": tech, "s": start, "r": run_id},
        )

    def is_booked(self, slot_id: str, run_id: str) -> bool:
        tech, start = _parse(slot_id)
        row = self._conn.execute(
            "SELECT 1 FROM appointments WHERE technician_id = %(t)s AND starts_at = %(s)s AND hold_run_id = %(r)s AND status = 'booked' AND deleted_at IS NULL",
            {"t": tech, "s": start, "r": run_id},
        ).fetchone()
        return row is not None

    def apply_fee(self, job_id: str, amount: float, key: str) -> None:
        EventRepository(self._conn).insert("fee_applied", {"job_id": job_id, "amount": amount, "key": key})

    def move(self, job_id: str, to: str, key: str) -> None:
        start = datetime.fromisoformat(str(to).replace("Z", "+00:00"))
        self._conn.execute(
            "UPDATE appointments SET starts_at = %(s)s, ends_at = %(s)s + (ends_at - starts_at) "
            "WHERE id = (SELECT appointment_id FROM jobs WHERE id = %(j)s) AND deleted_at IS NULL",
            {"s": start, "j": job_id},
        )


class PgTechs:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def zone(self, postal: str) -> str | None:
        rows = self._conn.execute("SELECT postal_code FROM service_areas WHERE deleted_at IS NULL").fetchall()
        return "service_area" if not rows or postal in {r["postal_code"] for r in rows} else None

    def qualified(self, skill: str, licence: str, zone: str | None, equipment: str) -> list[dict]:
        if zone is None:
            return []
        rows = self._conn.execute("SELECT id, skills, licenses FROM technicians WHERE active AND deleted_at IS NULL ORDER BY full_name").fetchall()
        out = []
        for row in rows:
            skills = list(row["skills"] or [])
            licences = list(row["licenses"] or []) + [s[8:] for s in skills if s.startswith("license:")]
            if (not skill or skill in skills) and (not licence or licence in licences):
                out.append({"id": str(row["id"]), "skills": skills, "licenses": licences})
        return out


class PgPrices:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def fee(self, kind: str) -> float:
        row = self._conn.execute("SELECT config->'fees'->>%(k)s AS v FROM tenants WHERE id = app_tenant()", {"k": kind}).fetchone()
        return float(row["v"]) if row and row["v"] is not None else float(DEFAULT_FEES[kind])


class PgPayers:
    def __init__(self, conn: Connection) -> None:
        self._repo = EventRepository(conn)

    def record(self, payer: dict) -> None:
        self._repo.insert("payer_recorded", payer)


class PgReminders:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def schedule(self, item: dict) -> None:
        self._conn.execute(
            "INSERT INTO booking_reminders (tenant_id, run_id, slot_id, kind, phone, body, due_at) "
            "VALUES (app_tenant(), %(run_id)s, %(slot_id)s, %(kind)s, %(phone)s, %(body)s, %(at)s) ON CONFLICT (tenant_id, run_id, kind) DO NOTHING",
            item,
        )

    def due(self, now: datetime) -> list[dict]:
        rows = self._conn.execute(
            "SELECT id, run_id, slot_id, kind, phone, body FROM booking_reminders WHERE sent_at IS NULL AND due_at <= %(now)s ORDER BY due_at LIMIT 200",
            {"now": now},
        ).fetchall()
        return [{**r, "id": str(r["id"])} for r in rows]

    def mark(self, item_id: str, sent: bool) -> None:
        self._conn.execute("UPDATE booking_reminders SET sent_at = now() WHERE id = %(i)s", {"i": item_id})


__all__ = ["PgCalendar", "PgPayers", "PgPrices", "PgReminders", "PgTechs"]
