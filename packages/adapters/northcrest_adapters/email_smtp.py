"""Email over SMTP, with the standard library only. Any provider that offers SMTP works."""

import os
import smtplib
from email.message import EmailMessage

_TIMEOUT_SECONDS = 15


class SmtpMailer:
    def __init__(self, host: str, port: int, sender: str, user: str = "", password: str = "") -> None:
        self._host = host
        self._port = port
        self._sender = sender
        self._user = user
        self._password = password

    @classmethod
    def from_env(cls) -> "SmtpMailer | None":
        """No host or no sender means email is not set up. Callers then say so instead of pretending."""
        host = os.environ.get("EMAIL_SMTP_HOST", "").strip()
        sender = os.environ.get("EMAIL_FROM", "").strip()
        if not host or not sender:
            return None
        port = int(os.environ.get("EMAIL_SMTP_PORT", "587").strip() or "587")
        return cls(host, port, sender, os.environ.get("EMAIL_SMTP_USER", "").strip(), os.environ.get("EMAIL_SMTP_PASSWORD", ""))

    def send(self, to: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = self._sender
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        with smtplib.SMTP(self._host, self._port, timeout=_TIMEOUT_SECONDS) as client:
            client.starttls()
            if self._user:
                client.login(self._user, self._password)
            client.send_message(message)
