"""Read and write one company's automation schedule. Tenant id is app_tenant(), never a parameter."""

from northcrest_core.automation import AutomationSettings, defaults, from_row
from psycopg import Connection

_SELECT = """
SELECT timezone, morning_briefing_hour, evening_briefing_hour, briefings_enabled,
       appointment_reminders_enabled, appointment_reminder_offsets_hours,
       send_window_start_hour, send_window_end_hour
FROM tenant_automation_settings
WHERE tenant_id = app_tenant()
"""


class AutomationStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def load(self) -> AutomationSettings:
        self.ensure()
        row = self._conn.execute(_SELECT).fetchone()
        zone = self._tenant_zone()
        return from_row(dict(row) if row else None, zone)

    def save(self, settings: AutomationSettings) -> AutomationSettings:
        self.ensure()
        self._conn.execute(
            """
            UPDATE tenant_automation_settings SET
              timezone = %(timezone)s,
              morning_briefing_hour = %(morning)s,
              evening_briefing_hour = %(evening)s,
              briefings_enabled = %(briefings)s,
              appointment_reminders_enabled = %(reminders)s,
              appointment_reminder_offsets_hours = %(offsets)s,
              send_window_start_hour = %(start)s,
              send_window_end_hour = %(end)s
            WHERE tenant_id = app_tenant()
            """,
            {
                "timezone": settings.timezone,
                "morning": settings.morning_briefing_hour,
                "evening": settings.evening_briefing_hour,
                "briefings": settings.briefings_enabled,
                "reminders": settings.appointment_reminders_enabled,
                "offsets": list(settings.appointment_reminder_offsets_hours),
                "start": settings.send_window_start_hour,
                "end": settings.send_window_end_hour,
            },
        )
        self._conn.execute("UPDATE tenants SET timezone = %s WHERE id = app_tenant()", (settings.timezone,))
        return self.load()

    def ensure(self) -> None:
        zone = self._tenant_zone()
        self._conn.execute(
            """
            INSERT INTO tenant_automation_settings (tenant_id, timezone)
            VALUES (app_tenant(), %s)
            ON CONFLICT (tenant_id) DO NOTHING
            """,
            (zone,),
        )

    def sent_offsets(self, appointment_id: str) -> set[int]:
        rows = self._conn.execute(
            """
            SELECT offset_hours FROM appointment_reminders
            WHERE appointment_id = %s AND status = 'sent'
            """,
            (appointment_id,),
        ).fetchall()
        return {int(row["offset_hours"] if isinstance(row, dict) else row[0]) for row in rows}

    def claim_reminder(self, appointment_id: str, offset_hours: int, phone: str, body: str) -> str | None:
        """Reserve this appointment and offset. None means it was already sent."""
        inserted = self._conn.execute(
            """
            INSERT INTO appointment_reminders (tenant_id, appointment_id, offset_hours, phone, body, status)
            VALUES (app_tenant(), %s, %s, %s, %s, 'failed')
            ON CONFLICT (tenant_id, appointment_id, offset_hours) DO NOTHING
            RETURNING id
            """,
            (appointment_id, offset_hours, phone, body),
        ).fetchone()
        if inserted is not None:
            return str(inserted["id"] if isinstance(inserted, dict) else inserted[0])
        existing = self._conn.execute(
            """
            SELECT id, status FROM appointment_reminders
            WHERE appointment_id = %s AND offset_hours = %s
            """,
            (appointment_id, offset_hours),
        ).fetchone()
        if existing is None or existing["status"] == "sent":
            return None
        return str(existing["id"])

    def mark_sent(self, reminder_id: str, provider: str, provider_id: str) -> None:
        self._conn.execute(
            """
            UPDATE appointment_reminders
            SET status = 'sent', provider = %s, provider_id = %s, sent_at = now(), error = ''
            WHERE id = %s
            """,
            (provider, provider_id, reminder_id),
        )

    def mark_failed(self, reminder_id: str, error: str) -> None:
        self._conn.execute(
            "UPDATE appointment_reminders SET status = 'failed', error = %s WHERE id = %s AND status <> 'sent'",
            (error[:300], reminder_id),
        )

    def upcoming(self, now) -> list[dict]:
        rows = self._conn.execute(
            """
            SELECT a.id, a.starts_at, a.status, a.title, c.full_name, c.phone
            FROM appointments a
            JOIN contacts c ON c.id = a.contact_id AND c.deleted_at IS NULL
            WHERE a.deleted_at IS NULL
              AND a.status = 'booked'
              AND a.starts_at > %s
              AND a.contact_id IS NOT NULL
            ORDER BY a.starts_at
            """,
            (now,),
        ).fetchall()
        return [dict(row) for row in rows]

    def company(self) -> dict:
        row = self._conn.execute(
            """
            SELECT t.name, t.timezone, coalesce(s.from_number, '') AS from_number,
                   coalesce(nullif(s.business_name, ''), t.name) AS business_name
            FROM tenants t
            LEFT JOIN texting_settings s ON s.tenant_id = t.id
            WHERE t.id = app_tenant()
            """
        ).fetchone()
        if row:
            return dict(row)
        return {"name": "", "timezone": defaults().timezone, "from_number": "", "business_name": ""}

    def _tenant_zone(self) -> str:
        row = self._conn.execute("SELECT timezone FROM tenants WHERE id = app_tenant()").fetchone()
        if not row:
            return defaults().timezone
        return str(row["timezone"] if isinstance(row, dict) else row[0])
