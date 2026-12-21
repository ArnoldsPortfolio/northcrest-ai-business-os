"""Sends mail from chat to the owner's own address. With no mail server set up it says so instead of pretending."""

from psycopg import Connection

from northcrest_adapters.email_smtp import SmtpMailer


class PostgresMailDesk:
    def __init__(self, conn: Connection, mailer: SmtpMailer | None = None) -> None:
        self._conn = conn
        self._mailer = mailer if mailer is not None else SmtpMailer.from_env()

    def configured(self) -> bool:
        return self._mailer is not None

    def owner_email(self, user_id: str) -> str:
        row = self._conn.execute("SELECT email FROM users WHERE id = %(id)s AND deleted_at IS NULL", {"id": user_id}).fetchone()
        return str(row["email"]) if row else ""

    def send(self, to: str, subject: str, body: str) -> None:
        if self._mailer is None:
            raise RuntimeError("email is not set up")
        from northcrest_db.pilot_usage import PilotUsage

        PilotUsage(self._conn).claim_email()
        self._mailer.send(to, subject, body)
