"""Postgres adapters for lead_response, built only from tables and code the repo already has: contacts, leads, service_areas, events, the consent table
and the push service. Every query runs in the session tenant's connection, so row-level security keeps companies apart.

Gaps, on purpose: there is no transcription provider yet (`NoTranscriber`),
and a lead is matched by phone only because contacts and leads store no street address.
"""

from datetime import UTC, datetime, time

from northcrest_db.repositories import EventRepository
from psycopg import Connection

_DIGITS = "right(regexp_replace(coalesce({col}, ''), '\\D', '', 'g'), 10)"
_RESPONDED = """
SELECT 1 FROM events WHERE name = 'lead_text_sent' AND payload->>'to' = %(to)s AND created_at >= now() - make_interval(mins => %(m)s) LIMIT 1
"""


def _ten(phone: str) -> str:
    return "".join(ch for ch in str(phone or "") if ch.isdigit())[-10:]


class PgLeads:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def recent_for(self, phone: str, address_key: str, within_minutes: int) -> dict | None:
        if not _ten(phone):
            return None
        row = self._conn.execute(
            f"""
            SELECT l.id FROM leads l JOIN contacts c ON c.id = l.contact_id
            WHERE l.deleted_at IS NULL AND c.deleted_at IS NULL AND {_DIGITS.format(col="c.phone")} = %(p)s
              AND l.created_at >= now() - make_interval(mins => %(m)s)
            ORDER BY l.created_at DESC LIMIT 1
            """,  # noqa: S608
            {"p": _ten(phone), "m": within_minutes},
        ).fetchone()
        if row is None:
            return None
        answered = self._conn.execute(_RESPONDED, {"to": _ten(phone), "m": within_minutes}).fetchone() is not None
        return {"lead_id": str(row["id"]), "responded": answered}

    def upsert(self, contact: dict, source: str) -> dict:
        phone = _ten(contact.get("phone", ""))
        found = self._conn.execute(
            f"""
            SELECT l.id AS lead_id, c.id AS contact_id FROM contacts c LEFT JOIN leads l ON l.contact_id = c.id AND l.deleted_at IS NULL
            WHERE c.deleted_at IS NULL AND {_DIGITS.format(col="c.phone")} = %(p)s AND %(p)s <> ''
            ORDER BY l.created_at DESC NULLS LAST LIMIT 1
            """,  # noqa: S608
            {"p": phone},
        ).fetchone()
        contact_id = str(found["contact_id"]) if found else self._new_contact(contact, phone)
        if found and found["lead_id"]:
            return {"lead_id": str(found["lead_id"]), "contact_id": contact_id, "created": False}
        row = self._conn.execute(
            "INSERT INTO leads (tenant_id, contact_id, source, status, urgency, problem, postal_code) "
            "VALUES (app_tenant(), %(c)s, %(s)s, 'open', 'routine', %(m)s, %(z)s) RETURNING id",
            {"c": contact_id, "s": source or "phone", "m": str(contact.get("message", ""))[:500], "z": str(contact.get("postal_code", ""))[:12]},
        ).fetchone()
        return {"lead_id": str(row["id"]), "contact_id": contact_id, "created": True}

    def _new_contact(self, contact: dict, phone: str) -> str:
        row = self._conn.execute(
            "INSERT INTO contacts (tenant_id, full_name, phone) VALUES (app_tenant(), %(n)s, %(p)s) RETURNING id",
            {"n": str(contact.get("name") or "Unknown caller")[:120], "p": f"+1{phone}" if phone else None},
        ).fetchone()
        return str(row["id"])

    def open_job(self, contact_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT id FROM jobs WHERE contact_id = %(c)s AND deleted_at IS NULL AND status NOT IN ('paid', 'lost', 'closed') ORDER BY created_at DESC LIMIT 1",
            {"c": contact_id},
        ).fetchone()
        return {"job_id": str(row["id"])} if row else None

    def has_unpaid_balance(self, contact_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM invoices WHERE contact_id = %(c)s AND deleted_at IS NULL AND balance_amount > 0 AND status NOT IN ('void', 'draft') LIMIT 1",
            {"c": contact_id},
        ).fetchone()
        return row is not None

    def flag(self, lead_id: str, flag: str) -> None:
        EventRepository(self._conn).insert("lead_flag", {"lead_id": lead_id, "flag": flag})

    def close(self, lead_id: str, reason: str) -> None:
        self._conn.execute("UPDATE leads SET status = 'closed', problem = problem WHERE id = %(i)s AND deleted_at IS NULL", {"i": lead_id})
        EventRepository(self._conn).insert("lead_closed", {"lead_id": lead_id, "reason": reason})

    def restore(self, lead_id: str) -> None:
        self._conn.execute("UPDATE leads SET status = 'open' WHERE id = %(i)s AND deleted_at IS NULL", {"i": lead_id})
        EventRepository(self._conn).insert("lead_restored", {"lead_id": lead_id})

    def block(self, phone: str) -> None:
        """A blocked number is a STOP on file, so no workflow can text it again."""
        self._conn.execute(
            "INSERT INTO consent_records (tenant_id, phone, channel, granted, source, evidence) "
            "VALUES (app_tenant(), %(p)s, 'sms', false, 'workflow_block', 'blocked by a person')",
            {"p": f"+1{_ten(phone)}"},
        )


class RecordingTexts:
    """Wraps the SMS provider so the next lead check can see that this number was already answered. It is still only reached through ConsentedTexts."""

    def __init__(self, texts, conn: Connection) -> None:
        self._texts, self._conn = texts, conn

    def send(self, to: str, body: str, key: str) -> dict:
        result = self._texts.send(to, body, key)
        EventRepository(self._conn).insert("lead_text_sent", {"to": _ten(to)})
        return result


class PgService:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def covers(self, address: str, postal_code: str) -> bool:
        rows = self._conn.execute("SELECT postal_code FROM service_areas WHERE deleted_at IS NULL").fetchall()
        return not rows or postal_code in {r["postal_code"] for r in rows}

    def supports(self, service: str) -> bool:
        return True

    def partners(self) -> list[str]:
        return []


def _as_time(value, default: str) -> time:
    if isinstance(value, time):
        return value.replace(tzinfo=None)
    return time.fromisoformat(str(value or default)[:5])


class PgClock:
    """Quiet hours come from the texting settings, and open hours are the rest of the day. Times are read in UTC until tenant time zones are wired."""

    def __init__(self, conn: Connection, now=None) -> None:
        self._conn, self._now = conn, now

    def now(self) -> datetime:
        return self._now() if self._now else datetime.now(UTC)

    def _quiet_window(self) -> tuple[time, time]:
        """The quiet hours people set under Settings, texting."""
        row = self._conn.execute("SELECT quiet_start, quiet_end FROM texting_settings").fetchone() or {}
        return _as_time(row.get("quiet_start"), "21:00"), _as_time(row.get("quiet_end"), "08:00")

    def quiet(self, now: datetime) -> bool:
        start, end = self._quiet_window()
        t = now.time().replace(tzinfo=None)
        return (t >= start or t < end) if start > end else (start <= t < end)

    def is_open(self, now: datetime) -> bool:
        return not self.quiet(now)


class NoTranscriber:
    """No transcription provider is wired yet. A voicemail with only a recording is triaged on its (empty) text and goes to a person."""

    def transcribe(self, recording: str) -> str:
        return ""


class PgEvents:
    def __init__(self, conn: Connection) -> None:
        self._repo = EventRepository(conn)

    def emit(self, name: str, data: dict) -> None:
        self._repo.insert(name, data)


class PagerNotice:
    """Pages the office through the push service the app already has. A failure never loses the lead."""

    def __init__(self, notify) -> None:
        self._notify = notify

    def page(self, summary: dict) -> None:
        why = summary.get("reason") or []
        self._notify(
            "Emergency lead",
            f"{summary.get('customer') or 'A caller'}: {', '.join(why) if isinstance(why, list) else why or 'needs a person now'}",
            "/approvals",
        )


__all__ = ["NoTranscriber", "PagerNotice", "PgClock", "PgEvents", "PgLeads", "PgService", "RecordingTexts"]
