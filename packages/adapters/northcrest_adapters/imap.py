"""Any mailbox over IMAP (reading) and SMTP (sending), for providers without a sign-in flow of their own.

The password is an app password the owner creates at their mail provider. Connections always use TLS (SSL on 993 and 465, STARTTLS on 143 and
587). Server names that point at private or internal addresses are refused so this cannot be used to probe the network. Error text never
includes the password or a message body.
"""

import imaplib
import ipaddress
import re
import smtplib
import socket
import ssl
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from email import message_from_bytes, policy
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr, parsedate_to_datetime

from northcrest_adapters.gmail import GmailError, html_to_text

IMAP_PORTS = (993, 143)
SMTP_PORTS = (465, 587)
DAYS = 30
PER_FOLDER = 50
BODY_LIMIT = 19000
SENT_NAMES = ("Sent", "Sent Items", "Sent Mail", "INBOX.Sent", "[Gmail]/Sent Mail")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class ImapError(GmailError):
    """A mailbox call failed. Safe to show a person. `reconnect` means the saved password no longer works."""


@dataclass(frozen=True)
class ServerSettings:
    imap_host: str
    imap_port: int
    smtp_host: str
    smtp_port: int
    username: str

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict) -> "ServerSettings":
        return cls(str(data["imap_host"]), int(data["imap_port"]), str(data["smtp_host"]), int(data["smtp_port"]), str(data["username"]))


def check_ports(settings: ServerSettings) -> None:
    """Ports must be the standard encrypted ones, and the username must be present."""
    if settings.imap_port not in IMAP_PORTS or settings.smtp_port not in SMTP_PORTS:
        raise ImapError("Use the encrypted ports: 993 or 143 for receiving, 465 or 587 for sending.")
    if not settings.username.strip() or "\n" in settings.username or "\r" in settings.username:
        raise ImapError("Enter the username for this mailbox.")


def check_settings(settings: ServerSettings) -> None:
    """Ports must be the standard encrypted ones and hosts must be public."""
    check_ports(settings)
    for host, port in ((settings.imap_host, settings.imap_port), (settings.smtp_host, settings.smtp_port)):
        check_host(host, port)


def check_host(host: str, port: int) -> None:
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", host or ""):
        raise ImapError("That server name does not look right.")
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ImapError(f"The server {host} could not be found.") from exc
    for item in found:
        address = ipaddress.ip_address(item[4][0])
        if not address.is_global:
            raise ImapError("That server name points to a private address, which is not allowed.")


def _date(days: int) -> str:
    when = datetime.now(timezone.utc) - timedelta(days=days)
    return f"{when.day:02d}-{MONTHS[when.month - 1]}-{when.year}"


class ImapMailbox:
    """A signed-in IMAP session. Reading only: messages are fetched with PEEK so nothing is marked as read."""

    def __init__(self, settings: ServerSettings, password: str) -> None:
        check_settings(settings)
        try:
            if settings.imap_port == 993:
                self._client = imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port, timeout=30, ssl_context=ssl.create_default_context())
            else:
                self._client = imaplib.IMAP4(settings.imap_host, settings.imap_port, timeout=30)
                self._client.starttls(ssl.create_default_context())
            self._client.login(settings.username, password)
        except imaplib.IMAP4.error as exc:
            raise ImapError("The mail server did not accept that username and password. Many providers need an app password.", reconnect=True) from exc
        except (OSError, ssl.SSLError) as exc:
            raise ImapError("The mail server could not be reached securely. Check the server name and port.") from exc

    def close(self) -> None:
        try:
            self._client.logout()
        except (imaplib.IMAP4.error, OSError):
            return

    def _sent_folder(self) -> str | None:
        status, listing = self._client.list()
        names = []
        for line in listing or []:
            text = line.decode("utf-8", "replace") if isinstance(line, bytes) else str(line)
            match = re.search(r'\((?P<flags>[^)]*)\) (?:"[^"]*"|NIL) (?P<name>.+)$', text)
            if match:
                name = match.group("name").strip().strip('"')
                names.append(name)
                if "\\Sent" in match.group("flags"):
                    return name
        return next((name for name in SENT_NAMES if name in names), None)

    def recent(self) -> list[dict]:
        """Raw messages from the last 30 days: the inbox and the sent folder, newest 50 of each."""
        found: list[dict] = []
        folders = ["INBOX"]
        sent = self._sent_folder()
        if sent:
            folders.append(sent)
        for folder in folders:
            status, _ = self._client.select(f'"{folder}"', readonly=True)
            if status != "OK":
                continue
            status, data = self._client.uid("SEARCH", None, "SINCE", _date(DAYS))
            uids = (data[0] or b"").split()[-PER_FOLDER:] if status == "OK" else []
            for uid in uids:
                status, parts = self._client.uid("FETCH", uid, "(BODY.PEEK[])")
                if status == "OK" and parts and isinstance(parts[0], tuple):
                    found.append({"folder": folder, "uid": uid.decode(), "raw": parts[0][1]})
        return found


def _ids(value: str | None) -> list[str]:
    return re.findall(r"<[^>]+>", value or "")


def parse_message(item: dict, account_address: str) -> dict:
    """One raw message in the shape the inbox stores, plus the thread root taken from its reference headers."""
    message = message_from_bytes(item["raw"], policy=policy.default)
    name, sender = parseaddr(str(message.get("From", "")))
    sender = sender.strip().lower()
    to_name, to_address = parseaddr(str(message.get("To", "")).split(",")[0])
    outgoing = sender == account_address.lower()
    body_part = message.get_body(preferencelist=("plain", "html"))
    text = ""
    if body_part is not None:
        content = body_part.get_content()
        text = html_to_text(content) if body_part.get_content_type() == "text/html" else str(content).strip()
    files = [part.get_filename() for part in message.iter_attachments() if part.get_filename()]
    try:
        when = parsedate_to_datetime(str(message.get("Date")))
        when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        when = datetime.now(timezone.utc)
    own = str(message.get("Message-ID", "")).strip()
    chain = _ids(str(message.get("References", ""))) or _ids(str(message.get("In-Reply-To", "")))
    key = f"{item['folder']}:{item['uid']}"
    return {
        "id": own or key,
        "direction": "out" if outgoing else "in",
        "from_name": name,
        "from_email": sender,
        "to_email": to_address.strip().lower() if outgoing else account_address.lower(),
        "other_name": to_name if outgoing else name,
        "other_email": to_address.strip().lower() if outgoing else sender,
        "subject": str(message.get("Subject", "")).strip() or "(no subject)",
        "rfc_message_id": own,
        "body": (text.replace("\r\n", "\n") or "(no text)")[:BODY_LIMIT],
        "attachments": files,
        "sent_at": when.astimezone(timezone.utc),
        "root": (chain[0] if chain else own) or key,
    }


def parse_conversations(items: list[dict], account_address: str) -> list[dict]:
    """Group messages by the first id in their References header, which stays the same as a conversation grows."""
    groups: dict[str, dict[str, dict]] = {}
    for item in items:
        parsed = parse_message(item, account_address)
        groups.setdefault(parsed["root"], {})[parsed["id"]] = parsed
    found = []
    for root, members in groups.items():
        ordered = sorted(members.values(), key=lambda entry: entry["sent_at"])
        found.append({"id": root, "version": f"{len(ordered)}:{ordered[-1]['id']}", "messages": ordered})
    return found


def build_reply(sender: str, to: str, subject: str, body: str, root: str = "", in_reply_to: str = "") -> tuple[EmailMessage, str]:
    """A reply ready to send, and the Message-ID it carries. References start at the conversation's first message."""
    for value in (sender, to, subject):
        if "\n" in value or "\r" in value:
            raise ImapError("That message has a line break where one is not allowed.")
    message = EmailMessage()
    message_id = make_msgid(domain=sender.split("@")[-1] or "localhost")
    message["Message-ID"] = message_id
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
        message["References"] = f"{root} {in_reply_to}" if root.startswith("<") and root != in_reply_to else in_reply_to
    message.set_content(body)
    return message, message_id


class Smtp:
    """Sends mail through the account's own SMTP server."""

    def _open(self, settings: ServerSettings, password: str):
        check_host(settings.smtp_host, settings.smtp_port)
        context = ssl.create_default_context()
        try:
            if settings.smtp_port == 465:
                client = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=30, context=context)
            else:
                client = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
                client.starttls(context=context)
            client.login(settings.username, password)
        except smtplib.SMTPAuthenticationError as exc:
            raise ImapError("The mail server did not accept that username and password for sending.", reconnect=True) from exc
        except (smtplib.SMTPException, OSError) as exc:
            raise ImapError("The sending server could not be reached securely. Check the server name and port.") from exc
        return client

    def verify(self, settings: ServerSettings, password: str) -> None:
        self._open(settings, password).quit()

    def send(self, settings: ServerSettings, password: str, message: EmailMessage) -> None:
        client = self._open(settings, password)
        try:
            client.send_message(message)
        except (smtplib.SMTPException, OSError) as exc:
            raise ImapError("The mail server would not send that message.") from exc
        finally:
            try:
                client.quit()
            except (smtplib.SMTPException, OSError):
                pass
