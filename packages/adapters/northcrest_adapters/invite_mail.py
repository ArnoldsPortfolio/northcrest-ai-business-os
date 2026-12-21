"""Invite delivery: keep the outbox row, and email the accept link when SMTP is set."""

import logging

from northcrest_db.team_store import OutboxInviteMail
from northcrest_team.ports import InviteLetter
from psycopg import Connection

from northcrest_adapters.email_smtp import SmtpMailer

log = logging.getLogger(__name__)


class DeskInviteMail:
    def __init__(self, conn: Connection, mailer: SmtpMailer | None, base_url: str) -> None:
        self._conn = conn
        self._outbox = OutboxInviteMail(conn)
        self._mailer = mailer
        self._base = base_url.rstrip("/")

    def send_invite(self, letter: InviteLetter) -> None:
        self._outbox.send_invite(letter)
        if self._mailer is None:
            return
        from northcrest_core.pilot import PilotCapExceeded
        from northcrest_db.pilot_usage import PilotUsage

        try:
            PilotUsage(self._conn).claim_email()
            self._mailer.send(letter.email, f"Join {letter.company_name}", self._body(letter))
        except PilotCapExceeded:
            raise
        except Exception:
            log.exception("invite email failed")

    def accept_url(self, letter_path: str) -> str:
        if not self._base:
            return letter_path
        return f"{self._base}{letter_path}"

    def _body(self, letter: InviteLetter) -> str:
        url = self.accept_url(letter.accept_path)
        return (
            f"You are invited to join {letter.company_name} as {letter.role_label}.\n\n"
            f"Open this link to choose a password and join:\n{url}\n\n"
            "The link works once and expires in 7 days."
        )
