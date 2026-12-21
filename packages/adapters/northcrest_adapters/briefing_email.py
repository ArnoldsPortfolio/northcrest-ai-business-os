"""Email the briefing to owners who asked for it. A briefing is marked sent only after every send worked."""

import logging
from datetime import datetime

from psycopg import Connection

logger = logging.getLogger("northcrest.worker")
FRESH_HOURS = 6  # an old briefing is not worth sending once email is finally set up


class PostgresBriefingEmail:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def enabled(self, user_id: str) -> bool:
        return self._conn.execute("SELECT 1 FROM briefing_email_optin WHERE user_id = %(u)s", {"u": user_id}).fetchone() is not None

    def set_enabled(self, user_id: str, on: bool) -> None:
        if on:
            self._conn.execute("INSERT INTO briefing_email_optin (tenant_id, user_id) VALUES (app_tenant(), %(u)s) ON CONFLICT DO NOTHING", {"u": user_id})
        else:
            self._conn.execute("DELETE FROM briefing_email_optin WHERE user_id = %(u)s", {"u": user_id})

    def unsent(self, now: datetime) -> list[dict]:
        return [
            dict(row)
            for row in self._conn.execute(
                "SELECT id, kind, body, recommendations FROM briefings "
                "WHERE emailed_at IS NULL AND created_at >= now() - make_interval(hours => %(hours)s) ORDER BY created_at",
                {"hours": FRESH_HOURS},
            ).fetchall()
        ]

    def recipients(self) -> list[str]:
        rows = self._conn.execute(
            """
            SELECT u.email FROM briefing_email_optin o JOIN users u ON u.id = o.user_id
            WHERE u.deleted_at IS NULL AND u.role = 'owner'
            """
        ).fetchall()
        return [str(row["email"]) for row in rows]

    def mark_sent(self, briefing_id: str, now: datetime) -> None:
        self._conn.execute("UPDATE briefings SET emailed_at = %(n)s WHERE id = %(id)s", {"n": now, "id": briefing_id})


def subject(kind: str) -> str:
    return "Your morning briefing" if kind == "morning" else "Your end-of-day summary"


def message(briefing: dict) -> str:
    lines = [str(briefing["body"])]
    recs = briefing.get("recommendations") or []
    if recs:
        lines += ["", "Worth your attention:"] + [f"- {item['title']} ({item['why']})" for item in recs[:5]]
    lines += ["", "Open the Insights page for details. Drafts are never sent for you."]
    return "\n".join(lines)


def send_unsent(conn: Connection, mailer, now: datetime) -> int:
    """Send each fresh, unsent briefing to the opted-in owners. Returns how many briefings went out."""
    if mailer is None:
        return 0
    store = PostgresBriefingEmail(conn)
    pending = store.unsent(now)
    to = store.recipients()
    sent = 0
    for briefing in pending:
        if not to:
            break
        try:
            from northcrest_db.pilot_usage import PilotUsage

            usage = PilotUsage(conn)
            for address in to:
                usage.claim_email()
                mailer.send(address, subject(str(briefing["kind"])), message(briefing))
        except Exception:
            logger.exception("briefing email failed")
            continue  # left unsent, so the next run tries again while it is still fresh
        store.mark_sent(str(briefing["id"]), now)
        sent += 1
    return sent
