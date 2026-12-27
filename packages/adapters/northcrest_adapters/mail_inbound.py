"""Turn the JSON an email-forwarding service posts into the message shape the inbox stores.

Works with a plain body ({"from", "to", "subject", "text"}) and with the common field names used by Postmark, Mailgun, SendGrid and Zapier.
Nothing here touches the database."""

import re
import uuid
from datetime import datetime, timezone
from email.utils import parseaddr, parsedate_to_datetime
from html import unescape

BODY_LIMIT = 20000


class InboundRejected(Exception):
    """The posted email cannot be stored. The text is safe to show the sender."""


def _first(data: dict, names: tuple[str, ...]):
    lowered = {str(key).lower(): value for key, value in data.items()}
    for name in names:
        value = lowered.get(name.lower())
        if value not in (None, "", [], {}):
            return value
    return ""


def _address(value) -> tuple[str, str]:
    if isinstance(value, list):
        value = value[0] if value else ""
    if isinstance(value, dict):
        return str(value.get("name") or value.get("Name") or "").strip(), str(
            value.get("email") or value.get("Email") or value.get("address") or ""
        ).strip().lower()
    name, address = parseaddr(str(value))
    return name.strip(), address.strip().lower()


def _plain(html: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n{3,}", "\n\n", unescape(text)).strip()


def _when(value) -> datetime:
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.strip().isdigit()):
        seconds = float(value)
        return datetime.fromtimestamp(seconds / 1000 if seconds > 1e11 else seconds, tz=timezone.utc)
    text = str(value or "").strip()
    if text:
        for parse in (lambda: datetime.fromisoformat(text.replace("Z", "+00:00")), lambda: parsedate_to_datetime(text)):
            try:
                parsed = parse()
            except (ValueError, TypeError):
                continue
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


def _ids(*values) -> list[str]:
    found: list[str] = []
    for value in values:
        if isinstance(value, list):
            value = " ".join(str(item) for item in value)
        found.extend(re.findall(r"<[^<>\s]+>", str(value or "")))
    return list(dict.fromkeys(found))


def _files(value) -> list[str]:
    names = []
    for item in value if isinstance(value, list) else []:
        name = item.get("filename") or item.get("name") or item.get("Name") if isinstance(item, dict) else item
        if name:
            names.append(str(name)[:200])
    return names[:20]


def normalize_subject(subject: str) -> str:
    return re.sub(r"^\s*((re|fwd?|aw)\s*:\s*)+", "", subject.strip(), flags=re.IGNORECASE).strip().lower()


def parse_inbound(data: dict, account_address: str) -> dict:
    """One posted email as an inbox message plus the ids used to find its conversation."""
    sender_name, sender = _address(_first(data, ("from", "sender", "from_email", "fromfull")))
    if "@" not in sender:
        raise InboundRejected("The email needs a sender address in the from field.")
    _, recipient = _address(_first(data, ("to", "recipient", "to_email", "tofull")))
    subject = " ".join(str(_first(data, ("subject",)) or "(no subject)").split())[:300] or "(no subject)"
    text = str(_first(data, ("text", "body", "plain", "textbody", "body-plain", "text_body", "stripped-text")) or "")
    if not text.strip():
        text = _plain(str(_first(data, ("html", "htmlbody", "body-html", "html_body"))))
    mid = str(_first(data, ("message_id", "message-id", "messageid", "messageId")) or "").strip()
    headers = data.get("headers") if isinstance(data.get("headers"), dict) else {}
    mid = mid or str(_first(headers, ("message-id",)) or "").strip()
    if mid and not mid.startswith("<"):
        mid = f"<{mid.strip('<>')}>"
    refs = _ids(
        _first(data, ("in_reply_to", "in-reply-to", "inreplyto")) or _first(headers, ("in-reply-to",)),
        _first(data, ("references",)) or _first(headers, ("references",)),
    )
    outgoing = sender == account_address.strip().lower()
    return {
        "id": mid or uuid.uuid4().hex,
        "direction": "out" if outgoing else "in",
        "from_name": sender_name[:120],
        "from_email": sender,
        "to_email": recipient or account_address.lower(),
        "other_name": "" if outgoing else sender_name[:120],
        "other_email": (recipient if outgoing else sender) or account_address.lower(),
        "subject": subject,
        "rfc_message_id": mid,
        "body": (text.replace("\r\n", "\n").strip() or "(no text)")[:BODY_LIMIT],
        "attachments": _files(_first(data, ("attachments", "files"))),
        "sent_at": _when(_first(data, ("date", "sent_at", "timestamp", "sent"))),
        "references": refs,
    }
