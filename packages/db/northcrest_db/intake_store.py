"""Postgres adapter for lead intake and texting. One query per method. Row-level security hides other tenants."""

from datetime import datetime

from psycopg import Connection

LAST10 = "right(regexp_replace(coalesce({col}, ''), '\\D', '', 'g'), 10)"


def last10(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())[-10:]


# lookups that run before a tenant is known: they call SECURITY DEFINER functions and return only ids -------------------------------------


def resolve_lead_key(conn: Connection, key_hash: str) -> dict | None:
    return conn.execute("SELECT * FROM app_resolve_lead_key(%s)", (key_hash,)).fetchone()


def resolve_meta_page(conn: Connection, page_id: str) -> dict | None:
    return conn.execute("SELECT * FROM app_resolve_meta_page(%s)", (page_id,)).fetchone()


def resolve_sms_number(conn: Connection, digits: str) -> dict | None:
    return conn.execute("SELECT * FROM app_resolve_sms_number(%s)", (digits,)).fetchone()


def resolve_sms_message(conn: Connection, provider_id: str) -> dict | None:
    return conn.execute("SELECT * FROM app_resolve_sms_message(%s)", (provider_id,)).fetchone()


class IntakeStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def _rows(self, sql: str, params: dict | None = None) -> list[dict]:
        return [dict(row) for row in self._conn.execute(sql, params or {}).fetchall()]

    def _one(self, sql: str, params: dict | None = None) -> dict | None:
        row = self._conn.execute(sql, params or {}).fetchone()
        return dict(row) if row else None

    # sources and the intake log ---------------------------------------------------------------

    def sources(self) -> list[dict]:
        return self._rows(
            """
            SELECT s.id, s.kind, s.label, s.key_hint, s.page_id, s.active, s.last_received_at, s.created_at,
              (SELECT count(*) FROM intake_events e WHERE e.source_id = s.id AND e.outcome = 'created') AS created_count,
              (SELECT count(*) FROM intake_events e WHERE e.source_id = s.id AND e.outcome = 'rejected') AS rejected_count
            FROM lead_sources s WHERE s.deleted_at IS NULL ORDER BY s.created_at
            """
        )

    def source(self, source_id: str) -> dict | None:
        return self._one("SELECT id, kind, label, active FROM lead_sources WHERE id = %(id)s AND deleted_at IS NULL", {"id": source_id})

    def insert_source(self, kind: str, label: str, key_hash: str | None, key_hint: str, page_id: str | None) -> str:
        row = self._conn.execute(
            "INSERT INTO lead_sources (tenant_id, kind, label, key_hash, key_hint, page_id) VALUES (app_tenant(), %s, %s, %s, %s, %s) RETURNING id",
            (kind, label, key_hash, key_hint, page_id),
        ).fetchone()
        return str((row or {})["id"])

    def set_source_key(self, source_id: str, key_hash: str, key_hint: str) -> None:
        self._conn.execute("UPDATE lead_sources SET key_hash = %s, key_hint = %s WHERE id = %s", (key_hash, key_hint, source_id))

    def set_source_active(self, source_id: str, active: bool) -> None:
        self._conn.execute("UPDATE lead_sources SET active = %s WHERE id = %s AND deleted_at IS NULL", (active, source_id))

    def touch_source(self, source_id: str) -> None:
        self._conn.execute("UPDATE lead_sources SET last_received_at = now() WHERE id = %s", (source_id,))

    def insert_event(self, source_id: str | None, kind: str, outcome: str, reason: str, lead_id: str | None, summary: dict) -> None:
        from psycopg.types.json import Jsonb

        self._conn.execute(
            "INSERT INTO intake_events (tenant_id, source_id, kind, outcome, reason, lead_id, summary) VALUES (app_tenant(), %s, %s, %s, %s, %s, %s)",
            (source_id, kind, outcome, reason, lead_id, Jsonb(summary)),
        )

    def recent_events(self, limit: int) -> list[dict]:
        return self._rows(
            """
            SELECT e.id, e.kind, e.outcome, e.reason, e.lead_id, e.summary, e.created_at, s.label AS source_label
            FROM intake_events e LEFT JOIN lead_sources s ON s.id = e.source_id
            ORDER BY e.created_at DESC LIMIT %(n)s
            """,
            {"n": limit},
        )

    # contacts, leads, consent ----------------------------------------------------------------

    def lead_by_external(self, external_id: str) -> dict | None:
        return self._one("SELECT id, contact_id FROM leads WHERE external_id = %(e)s AND deleted_at IS NULL", {"e": external_id})

    def contact_by(self, phone: str, email: str) -> str | None:
        if phone:
            row = self._one(
                f"SELECT id FROM contacts WHERE deleted_at IS NULL AND {LAST10.format(col='phone')} = %(p)s LIMIT 1",  # noqa: S608
                {"p": last10(phone)},
            )
            if row:
                return str(row["id"])
        if email:
            row = self._one("SELECT id FROM contacts WHERE deleted_at IS NULL AND lower(email) = %(e)s LIMIT 1", {"e": email})
            if row:
                return str(row["id"])
        return None

    def insert_contact(self, name: str, phone: str, email: str) -> str:
        row = self._conn.execute(
            "INSERT INTO contacts (tenant_id, full_name, phone, email) VALUES (app_tenant(), %s, %s, %s) RETURNING id",
            (name, f"+{phone}" if phone else None, email or None),
        ).fetchone()
        return str((row or {})["id"])

    def insert_lead(self, contact_id: str, lead: dict) -> str:
        row = self._conn.execute(
            """
            INSERT INTO leads (tenant_id, contact_id, source, campaign, status, stage, problem, postal_code, external_id, urgency)
            VALUES (app_tenant(), %(c)s, %(source)s, %(campaign)s, 'open', 'new', %(problem)s, %(postal_code)s, %(external_id)s, 'routine')
            RETURNING id
            """,
            {"c": contact_id, **lead, "external_id": lead["external_id"] or None},
        ).fetchone()
        return str((row or {})["id"])

    def record_consent(self, phone: str, granted: bool, source: str, evidence: str) -> None:
        self._conn.execute(
            "INSERT INTO consent_records (tenant_id, phone, channel, granted, source, evidence) VALUES (app_tenant(), %s, 'sms', %s, %s, %s)",
            (f"+{phone}", granted, source, evidence[:600]),
        )

    def consent_state(self, phone: str) -> bool | None:
        """The newest decision for this number decides. None means nobody has ever answered."""
        row = self._one(
            "SELECT granted FROM consent_records WHERE deleted_at IS NULL AND channel = 'sms' "  # noqa: S608
            f"AND {LAST10.format(col='phone')} = %(p)s ORDER BY created_at DESC, id LIMIT 1",
            {"p": last10(phone)},
        )
        return None if row is None else bool(row["granted"])

    def consent_history(self, phone: str) -> list[dict]:
        return self._rows(
            "SELECT granted, source, evidence, created_at FROM consent_records WHERE deleted_at IS NULL AND channel = 'sms' "  # noqa: S608
            f"AND {LAST10.format(col='phone')} = %(p)s ORDER BY created_at DESC LIMIT 10",
            {"p": last10(phone)},
        )

    def tenant(self) -> dict:
        return self._one("SELECT id, name, timezone FROM tenants WHERE id = app_tenant()") or {"name": "", "timezone": "America/Los_Angeles"}

    # texting settings and automations -----------------------------------------------------------

    def ensure_texting(self, defaults: list[dict]) -> None:
        self._conn.execute("INSERT INTO texting_settings (tenant_id) VALUES (app_tenant()) ON CONFLICT (tenant_id) DO NOTHING")
        for item in defaults:
            self._conn.execute(
                "INSERT INTO sms_automations (tenant_id, key, label, body, delay_minutes) VALUES (app_tenant(), %(key)s, %(label)s, %(body)s, %(delay)s) "
                "ON CONFLICT (tenant_id, key) DO NOTHING",
                item,
            )

    def texting_settings(self) -> dict:
        return self._one("SELECT from_number, quiet_start, quiet_end, business_name, help_reply FROM texting_settings") or {}

    def save_texting_settings(self, fields: dict) -> None:
        self._conn.execute(
            "UPDATE texting_settings SET from_number = %(from_number)s, quiet_start = %(quiet_start)s, quiet_end = %(quiet_end)s, "
            "business_name = %(business_name)s, help_reply = %(help_reply)s, updated_at = now()",
            fields,
        )

    def automations(self) -> list[dict]:
        return self._rows("SELECT key, label, body, enabled, delay_minutes FROM sms_automations ORDER BY delay_minutes, key")

    def save_automation(self, key: str, enabled: bool, body: str, delay: int) -> bool:
        result = self._conn.execute(
            "UPDATE sms_automations SET enabled = %s, body = %s, delay_minutes = %s, updated_at = now() WHERE key = %s", (enabled, body, delay, key)
        )
        return result.rowcount > 0

    # messages ------------------------------------------------------------------------------------

    def insert_sms(self, fields: dict) -> str | None:
        row = self._conn.execute(
            """
            INSERT INTO sms_messages (tenant_id, contact_id, lead_id, phone, direction, body, status, block_reason, provider, provider_id, error,
              automation_key, send_after, sent_at, created_by)
            VALUES (app_tenant(), %(contact_id)s, %(lead_id)s, %(phone)s, %(direction)s, %(body)s, %(status)s, %(block_reason)s, %(provider)s,
              %(provider_id)s, %(error)s, %(automation_key)s, %(send_after)s, %(sent_at)s, %(created_by)s)
            ON CONFLICT DO NOTHING RETURNING id
            """,
            fields,
        ).fetchone()
        return str(row["id"]) if row else None

    def update_sms(self, sms_id: str, fields: dict) -> None:
        sets = ", ".join(f"{name} = %({name})s" for name in fields)
        self._conn.execute(f"UPDATE sms_messages SET {sets} WHERE id = %(id)s", {**fields, "id": sms_id})  # noqa: S608

    def sms_by_provider(self, provider_id: str) -> dict | None:
        return self._one("SELECT id, status FROM sms_messages WHERE provider_id = %(p)s", {"p": provider_id})

    def due(self, now: datetime, limit: int = 50) -> list[dict]:
        return self._rows(
            "SELECT id, phone, body, contact_id, lead_id FROM sms_messages WHERE status = 'queued' AND send_after <= %(now)s ORDER BY send_after LIMIT %(n)s",
            {"now": now, "n": limit},
        )

    def threads(self) -> list[dict]:
        return self._rows(
            f"""
            WITH ranked AS (
              SELECT m.*, {LAST10.format(col="m.phone")} AS key,
                row_number() OVER (PARTITION BY {LAST10.format(col="m.phone")} ORDER BY m.created_at DESC) AS rn
              FROM sms_messages m
            )
            SELECT r.key, r.phone, r.body, r.direction, r.status, r.created_at, r.contact_id,
              (SELECT c.full_name FROM contacts c WHERE c.id = r.contact_id) AS contact_name,
              (SELECT count(*) FROM sms_messages u WHERE {LAST10.format(col="u.phone")} = r.key AND u.direction = 'in' AND u.read_at IS NULL) AS unread
            FROM ranked r WHERE r.rn = 1 ORDER BY r.created_at DESC LIMIT 100
            """  # noqa: S608
        )

    def thread(self, phone: str) -> list[dict]:
        return self._rows(
            f"SELECT id, direction, body, status, block_reason, error, automation_key, created_at, send_after FROM sms_messages "  # noqa: S608
            f"WHERE {LAST10.format(col='phone')} = %(p)s ORDER BY created_at LIMIT 200",
            {"p": last10(phone)},
        )

    def mark_read(self, phone: str) -> None:
        self._conn.execute(
            f"UPDATE sms_messages SET read_at = now() WHERE direction = 'in' AND read_at IS NULL AND {LAST10.format(col='phone')} = %s",  # noqa: S608
            (last10(phone),),
        )

    def contact_for_phone(self, phone: str) -> dict | None:
        return self._one(
            f"SELECT id, full_name, phone FROM contacts WHERE deleted_at IS NULL AND {LAST10.format(col='phone')} = %(p)s LIMIT 1",  # noqa: S608
            {"p": last10(phone)},
        )

    def contact(self, contact_id: str) -> dict | None:
        return self._one("SELECT id, full_name, phone FROM contacts WHERE id = %(id)s AND deleted_at IS NULL", {"id": contact_id})

    def lead_for_contact(self, contact_id: str) -> dict | None:
        return self._one("SELECT id FROM leads WHERE contact_id = %(c)s AND deleted_at IS NULL ORDER BY created_at DESC LIMIT 1", {"c": contact_id})

    # visits ---------------------------------------------------------------------------------------

    def technicians(self) -> list[dict]:
        return self._rows("SELECT id, full_name FROM technicians WHERE deleted_at IS NULL AND active ORDER BY full_name")

    def lead_with_contact(self, lead_id: str) -> dict | None:
        return self._one(
            "SELECT l.id, l.contact_id, l.problem, c.full_name, c.phone FROM leads l JOIN contacts c ON c.id = l.contact_id "
            "WHERE l.id = %(id)s AND l.deleted_at IS NULL",
            {"id": lead_id},
        )

    def visit_clash(self, technician_id: str, starts_at: datetime, ends_at: datetime) -> bool:
        return (
            self._one(
                "SELECT 1 AS hit FROM appointments WHERE technician_id = %(t)s AND deleted_at IS NULL AND status IN ('held', 'booked', 'in_progress') "
                "AND starts_at < %(e)s AND ends_at > %(s)s LIMIT 1",
                {"t": technician_id, "s": starts_at, "e": ends_at},
            )
            is not None
        )

    def insert_visit(self, contact_id: str, technician_id: str, starts_at: datetime, ends_at: datetime, title: str) -> str:
        row = self._conn.execute(
            "INSERT INTO appointments (tenant_id, contact_id, technician_id, starts_at, ends_at, status, title) "
            "VALUES (app_tenant(), %(c)s, %(t)s, %(s)s, %(e)s, 'booked', %(title)s) RETURNING id",
            {"c": contact_id, "t": technician_id, "s": starts_at, "e": ends_at, "title": title[:120]},
        ).fetchone()
        return str((row or {})["id"])

    def next_visit(self, contact_id: str, now: datetime) -> dict | None:
        """The soonest visit still ahead for this person, with the technician's name."""
        return self._one(
            "SELECT a.id, a.starts_at, t.full_name AS technician_name FROM appointments a JOIN technicians t ON t.id = a.technician_id "
            "WHERE a.contact_id = %(c)s AND a.deleted_at IS NULL AND a.status IN ('held', 'booked') AND a.starts_at > %(now)s "
            "ORDER BY a.starts_at LIMIT 1",
            {"c": contact_id, "now": now},
        )

    def booked_candidates(self, delay_minutes: int, now: datetime) -> list[dict]:
        """Leads with a visit booked after (or without) their first text, and no booking text yet. Consent is checked by the caller."""
        return self._rows(
            """
            SELECT l.id AS lead_id, a.contact_id, c.full_name, c.phone
            FROM appointments a
            JOIN contacts c ON c.id = a.contact_id AND c.deleted_at IS NULL AND c.phone IS NOT NULL
            JOIN LATERAL (SELECT id FROM leads WHERE contact_id = a.contact_id AND deleted_at IS NULL AND status = 'open'
                          ORDER BY created_at DESC LIMIT 1) l ON true
            WHERE a.deleted_at IS NULL AND a.status = 'booked' AND a.starts_at > %(now)s
              AND a.created_at <= %(now)s - make_interval(mins => %(d)s)
              AND a.created_at >= %(now)s - interval '3 days'
              AND NOT EXISTS (SELECT 1 FROM sms_messages m WHERE m.lead_id = l.id AND m.automation_key = 'booked')
              AND NOT EXISTS (SELECT 1 FROM sms_messages m WHERE m.lead_id = l.id AND m.automation_key = 'new_lead' AND m.created_at >= a.created_at)
            ORDER BY a.created_at LIMIT 50
            """,
            {"now": now, "d": delay_minutes},
        )

    def first_message_candidates(self, delay_minutes: int, now: datetime) -> list[dict]:
        """Leads that came in long enough ago and have not had the first text. Consent is checked by the caller."""
        return self._rows(
            """
            SELECT l.id AS lead_id, l.contact_id, c.full_name, c.phone
            FROM leads l JOIN contacts c ON c.id = l.contact_id
            WHERE l.deleted_at IS NULL AND l.status = 'open' AND c.phone IS NOT NULL
              AND l.created_at <= %(now)s - make_interval(mins => %(d)s)
              AND l.created_at >= %(now)s - interval '3 days'
              AND NOT EXISTS (SELECT 1 FROM sms_messages m WHERE m.lead_id = l.id AND m.automation_key = 'new_lead')
            ORDER BY l.created_at LIMIT 50
            """,
            {"now": now, "d": delay_minutes},
        )

    def follow_up_candidates(self, delay_minutes: int, now: datetime) -> list[dict]:
        """Leads whose first text went out long ago, who never answered, and who have not had a follow-up."""
        return self._rows(
            f"""
            SELECT l.id AS lead_id, l.contact_id, c.full_name, c.phone
            FROM leads l JOIN contacts c ON c.id = l.contact_id
            JOIN sms_messages first ON first.lead_id = l.id AND first.automation_key = 'new_lead' AND first.status IN ('sent', 'delivered')
            WHERE l.deleted_at IS NULL AND l.status = 'open' AND l.stage IN ('new', 'contacted')
              AND first.sent_at <= %(now)s - make_interval(mins => %(d)s)
              AND NOT EXISTS (SELECT 1 FROM sms_messages m WHERE m.lead_id = l.id AND m.automation_key = 'follow_up')
              AND NOT EXISTS (
                SELECT 1 FROM sms_messages i WHERE i.direction = 'in' AND i.created_at >= first.sent_at
                  AND {LAST10.format(col="i.phone")} = {LAST10.format(col="c.phone")})
            ORDER BY first.sent_at LIMIT 50
            """,  # noqa: S608
            {"now": now, "d": delay_minutes},
        )
