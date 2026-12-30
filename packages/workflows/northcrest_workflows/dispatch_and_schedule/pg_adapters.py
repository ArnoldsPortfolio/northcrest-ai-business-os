"""Postgres adapters for dispatch_and_schedule: the jobs, appointments and technicians the dispatch board already reads, plus the scoring columns from
migration 0080. Assigning a job moves its appointment too, so the board and the scorer always see one calendar.

Gaps, on purpose: drive times come from the tenant's `drive_matrix` setting (zone pairs like "north>south") and default to 30 minutes, "known customers"
is not tracked, a technician's zone and GPS are columns somebody or something must keep fresh (nothing updates them yet), days are read in UTC, and a trip fee
is saved as an event until invoices can take it.
"""

from datetime import UTC, datetime

from northcrest_db.repositories import EventRepository
from psycopg import Connection

_JOB = """
SELECT j.id, j.status, j.priority, j.service, j.skill, j.license, j.zone, j.trainee_ok, j.requires_equipment, j.flags, j.technician_id, j.extra_tech_ids,
       j.checked_in_at, j.contact_id, a.starts_at, a.ends_at, c.full_name, c.phone
FROM jobs j LEFT JOIN appointments a ON a.id = j.appointment_id LEFT JOIN contacts c ON c.id = j.contact_id
WHERE j.deleted_at IS NULL
"""
_PRIORITY = {"emergency": "P1", "urgent": "P2", "standard": "P3", "low": "P4"}
_DONE = ("completed", "paid", "done", "lost", "closed")


def _priority(value: str) -> str:
    return value if value in ("P1", "P2", "P3", "P4") else _PRIORITY.get(value, "P3")


def _digits(phone) -> str:
    return "".join(ch for ch in str(phone or "") if ch.isdigit())[-10:]


def _iso(value) -> str:
    return value.astimezone(UTC).isoformat() if value else ""


def _job(row: dict) -> dict:
    techs = [str(row["technician_id"])] if row["technician_id"] else []
    techs += [str(t) for t in row["extra_tech_ids"] or []]
    return {
        "id": str(row["id"]),
        "service": row["service"],
        "skill": row["skill"],
        "license": row["license"],
        "zone": row["zone"],
        "start": _iso(row["starts_at"]),
        "end": _iso(row["ends_at"]),
        "priority": _priority(row["priority"]),
        "trainee_ok": row["trainee_ok"],
        "requires_equipment": row["requires_equipment"],
        "flags": list(row["flags"] or []),
        "customer_id": str(row["contact_id"] or ""),
        "customer": {"name": row["full_name"] or "", "phone": _digits(row["phone"])},
        "status": "done" if row["status"] in _DONE else row["status"] if row["status"] in ("scheduled", "deferred") else "scheduled",
        "tech": techs[0] if techs else None,
        "techs": techs,
        "checked_in": row["checked_in_at"] is not None,
    }


class PgBoard:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def job(self, job_id: str) -> dict:
        row = self._conn.execute(f"{_JOB} AND j.id = %(i)s", {"i": job_id}).fetchone()  # noqa: S608
        if row is None:
            raise KeyError(job_id)
        return _job(row)

    def customer(self, job_id: str) -> dict:
        return self.job(job_id)["customer"]

    def assigned_tech(self, job_id: str) -> str:
        return self.job(job_id)["tech"] or ""

    def assign(self, job_id: str, techs: list[str], key: str) -> None:
        self._conn.execute(
            "UPDATE jobs SET technician_id = %(t)s, extra_tech_ids = %(x)s::uuid[], status = 'scheduled' WHERE id = %(j)s",
            {"t": techs[0], "x": techs[1:], "j": job_id},
        )
        self._conn.execute(
            "UPDATE appointments SET technician_id = %(t)s, status = 'booked' WHERE id = (SELECT appointment_id FROM jobs WHERE id = %(j)s)",
            {"t": techs[0], "j": job_id},
        )

    def unassign(self, job_id: str, key: str) -> None:
        self._conn.execute("UPDATE jobs SET technician_id = NULL, extra_tech_ids = '{}' WHERE id = %(j)s", {"j": job_id})
        self._conn.execute("UPDATE appointments SET technician_id = NULL WHERE id = (SELECT appointment_id FROM jobs WHERE id = %(j)s)", {"j": job_id})

    def defer(self, job_id: str, key: str) -> None:
        self.unassign(job_id, key)
        self._conn.execute("UPDATE jobs SET status = 'deferred' WHERE id = %(j)s", {"j": job_id})
        self._conn.execute("UPDATE appointments SET status = 'cancelled' WHERE id = (SELECT appointment_id FROM jobs WHERE id = %(j)s)", {"j": job_id})

    def jobs_for(self, tech_id: str, day: str) -> list[dict]:
        rows = self._conn.execute(
            f"{_JOB} AND (j.technician_id = %(t)s OR %(t)s = ANY(j.extra_tech_ids)) AND j.status <> ALL(%(done)s) "  # noqa: S608
            "AND (%(d)s = '' OR (a.starts_at AT TIME ZONE 'UTC')::date = %(d)s::date)",
            {"t": tech_id, "d": day or "", "done": list(_DONE)},
        ).fetchall()
        return [{k: v for k, v in _job(r).items() if k in ("id", "start", "end", "priority")} for r in rows]

    def assigned_jobs(self) -> list[dict]:
        rows = self._conn.execute(f"{_JOB} AND j.technician_id IS NOT NULL AND j.status <> ALL(%(done)s)", {"done": list(_DONE)}).fetchall()  # noqa: S608
        return [_job(r) for r in rows if r["starts_at"]]

    def jobs_day(self, day: str) -> list[dict]:
        rows = self._conn.execute(f"{_JOB} AND (a.starts_at AT TIME ZONE 'UTC')::date = %(d)s::date", {"d": day}).fetchall()  # noqa: S608
        return [_job(r) for r in rows]

    def open_jobs(self, day: str) -> list[dict]:
        """Jobs waiting for a technician on that day, which is what a surge is counted from."""
        rows = self._conn.execute(
            f"{_JOB} AND j.technician_id IS NULL AND j.status <> ALL(%(done)s) AND (a.starts_at AT TIME ZONE 'UTC')::date = %(d)s::date",  # noqa: S608
            {"done": [*_DONE, "deferred"], "d": day},
        ).fetchall()
        return [_job(r) for r in rows]

    def apply_fee(self, job_id: str, amount: float, key: str) -> None:
        EventRepository(self._conn).insert("fee_applied", {"job_id": job_id, "amount": amount, "key": key})


class PgRoster:
    def __init__(self, conn: Connection, board: PgBoard, clock) -> None:
        self._conn, self._board, self._clock = conn, board, clock

    def techs(self, day: str) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM technicians WHERE active AND deleted_at IS NULL ORDER BY full_name").fetchall()
        now = self._clock.now()
        return [self._tech(r, day, now) for r in rows]

    def _tech(self, row: dict, day: str, now: datetime) -> dict:
        gps_at = row["gps_at"]
        return {
            "id": str(row["id"]),
            "name": row["full_name"],
            "skills": [s for s in row["skills"] or [] if not s.startswith("license:")],
            "licenses": list(row["licenses"] or []) + [s[8:] for s in row["skills"] or [] if s.startswith("license:")],
            "zones": list(row["zones"] or []),
            "zone": row["zone"],
            "level": row["level"],
            "supervisor": str(row["supervisor_id"] or ""),
            "on_shift": row["on_shift"],
            "shift_end": _iso(row["shift_end"]),
            "equipment": list(row["equipment"] or []),
            "gps": {"zone": row["gps_zone"], "confidence": float(row["gps_confidence"]), "age_seconds": (now - gps_at).total_seconds() if gps_at else 10**9},
            "jobs": self._board.jobs_for(str(row["id"]), day),
        }

    def matrix(self) -> dict:
        row = self._conn.execute("SELECT config->'drive_matrix' AS m FROM tenants WHERE id = app_tenant()").fetchone()
        return dict((row or {}).get("m") or {})


__all__ = ["PgBoard", "PgRoster"]
