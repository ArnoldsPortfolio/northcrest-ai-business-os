"""Gmail over OAuth. Needs GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET from a Google Cloud OAuth client.

Reads with gmail.readonly and sends with gmail.send. Nothing else is asked for. Error text never includes a token, a secret or a message body.
"""

import base64
import html
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import parseaddr
from urllib.parse import urlencode

import httpx

AUTHORIZE = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN = "https://oauth2.googleapis.com/token"
REVOKE = "https://oauth2.googleapis.com/revoke"
API = "https://gmail.googleapis.com/gmail/v1/users/me"
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/gmail.send"]
# Recent real conversations only: no spam, trash, promotions, social or forum mail.
QUERY = "newer_than:30d -category:promotions -category:social -category:forums"
MAX_THREADS = 50
BODY_LIMIT = 19000


class GmailError(Exception):
    """A Gmail call failed. Safe to show a person. `reconnect` means the sign-in no longer works."""

    def __init__(self, message: str, reconnect: bool = False) -> None:
        super().__init__(message)
        self.reconnect = reconnect


@dataclass(frozen=True)
class GmailConfig:
    client_id: str
    client_secret: str
    redirect_uri: str

    @classmethod
    def from_env(cls, base_url: str) -> "GmailConfig | None":
        client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
        secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
        if not (client_id and secret and base_url):
            return None
        return cls(client_id, secret, f"{base_url.rstrip('/')}/v1/mail/gmail/callback")


def authorize_url(config: GmailConfig, state: str) -> str:
    query = {
        "client_id": config.client_id,
        "redirect_uri": config.redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{AUTHORIZE}?{urlencode(query)}"


def _http(client: httpx.Client | None) -> httpx.Client:
    return client or httpx.Client(timeout=30)


def _token(config: GmailConfig, form: dict, client: httpx.Client | None) -> dict:
    data = {"client_id": config.client_id, "client_secret": config.client_secret, **form}
    try:
        response = _http(client).post(TOKEN, data=data)
    except httpx.HTTPError as exc:
        raise GmailError("Google could not be reached. Try again in a minute.") from exc
    if response.status_code != 200:
        raise GmailError("Google did not accept the sign-in. Connect Gmail again.", reconnect=True)
    body = response.json()
    return {"access_token": body["access_token"], "refresh_token": body.get("refresh_token", ""), "expires_in": int(body.get("expires_in", 3600))}


def exchange_code(config: GmailConfig, code: str, client: httpx.Client | None = None) -> dict:
    return _token(config, {"grant_type": "authorization_code", "redirect_uri": config.redirect_uri, "code": code}, client)


def refresh(config: GmailConfig, refresh_token: str, client: httpx.Client | None = None) -> dict:
    return _token(config, {"grant_type": "refresh_token", "refresh_token": refresh_token}, client)


def revoke(token: str, client: httpx.Client | None = None) -> None:
    """Tell Google to forget this sign-in. Best effort: a failure here must not block disconnecting."""
    try:
        _http(client).post(REVOKE, data={"token": token})
    except httpx.HTTPError:
        return


class GmailClient:
    def __init__(self, access_token: str, client: httpx.Client | None = None) -> None:
        self._headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}
        self._client = _http(client)

    def _call(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = self._client.request(method, f"{API}{path}", headers=self._headers, **kwargs)
        except httpx.HTTPError as exc:
            raise GmailError("Gmail could not be reached. Try again in a minute.") from exc
        if response.status_code == 401:
            raise GmailError("Gmail sign-in expired. Connect Gmail again.", reconnect=True)
        if response.status_code == 403:
            raise GmailError("Google would not allow that. Connect Gmail again and accept both permissions.", reconnect=True)
        if response.status_code == 429:
            raise GmailError("Gmail asked us to slow down. Try again in a few minutes.")
        if response.status_code not in (200, 201):
            raise GmailError("Gmail could not do that.")
        return response.json()

    def address(self) -> str:
        return str(self._call("GET", "/profile").get("emailAddress", "")).strip().lower()

    def recent_threads(self) -> list[dict]:
        """The newest conversations as Gmail lists them: an id and a version marker for each."""
        found = self._call("GET", "/threads", params={"q": QUERY, "maxResults": MAX_THREADS})
        return [{"id": row["id"], "version": str(row.get("historyId", ""))} for row in found.get("threads", [])]

    def thread(self, thread_id: str) -> dict:
        return self._call("GET", f"/threads/{thread_id}", params={"format": "full"})

    def send(self, raw: str, thread_id: str | None) -> dict:
        body = {"raw": raw}
        if thread_id:
            body["threadId"] = thread_id
        return self._call("POST", "/messages/send", json=body)


def _header(payload: dict, name: str) -> str:
    for item in payload.get("headers", []):
        if item.get("name", "").lower() == name.lower():
            return str(item.get("value", ""))
    return ""


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")


def _parts(payload: dict):
    yield payload
    for child in payload.get("parts", []) or []:
        yield from _parts(child)


def html_to_text(markup: str) -> str:
    """HTML as plain text: scripts and styles dropped, block ends become line breaks, tags removed."""
    stripped = re.sub(r"<(script|style).*?</\1>", " ", markup, flags=re.S | re.I)
    stripped = re.sub(r"<br\s*/?>|</p>|</div>", "\n", stripped, flags=re.I)
    return html.unescape(re.sub(r"<[^>]+>", " ", stripped)).strip()


def _text(payload: dict) -> str:
    """Plain text if the message has it, otherwise the HTML with its tags removed."""
    plain, markup = "", ""
    for part in _parts(payload):
        data = (part.get("body") or {}).get("data")
        if not data or part.get("filename"):
            continue
        if part.get("mimeType") == "text/plain" and not plain:
            plain = _decode(data)
        elif part.get("mimeType") == "text/html" and not markup:
            markup = _decode(data)
    if plain.strip():
        return plain.strip()
    return html_to_text(markup)


def parse_message(message: dict, account_address: str) -> dict:
    """One Gmail message in the shape the inbox stores."""
    payload = message.get("payload", {})
    name, address = parseaddr(_header(payload, "From"))
    sender = address.strip().lower()
    labels = set(message.get("labelIds", []))
    outgoing = sender == account_address.lower() or "SENT" in labels
    to_name, to_address = parseaddr(_header(payload, "To").split(",")[0])
    other_name, other_address = (to_name, to_address.strip().lower()) if outgoing else (name, sender)
    files = [part["filename"] for part in _parts(payload) if part.get("filename")]
    body = _text(payload).replace("\r\n", "\n")
    return {
        "id": message["id"],
        "direction": "out" if outgoing else "in",
        "from_name": name,
        "from_email": sender,
        "to_email": to_address.strip().lower() if outgoing else account_address.lower(),
        "other_name": other_name,
        "other_email": other_address,
        "subject": _header(payload, "Subject").strip() or "(no subject)",
        "rfc_message_id": _header(payload, "Message-ID").strip(),
        "body": (body or "(no text)")[:BODY_LIMIT],
        "attachments": files,
        "sent_at": datetime.fromtimestamp(int(message.get("internalDate", "0")) / 1000, tz=timezone.utc),
    }


def parse_thread(thread: dict, account_address: str) -> dict:
    """A Gmail conversation: its messages oldest first, the other person, and the subject from the first message."""
    messages = sorted((parse_message(item, account_address) for item in thread.get("messages", [])), key=lambda item: item["sent_at"])
    return {"id": thread["id"], "version": str(thread.get("historyId", "")), "messages": messages}


def build_reply(sender: str, to: str, subject: str, body: str, in_reply_to: str = "") -> str:
    """The reply as a raw message Gmail accepts. Headers keep it in the same conversation for the other person too."""
    for value in (sender, to, subject):
        if "\n" in value or "\r" in value:
            raise GmailError("That message has a line break where one is not allowed.")
    message = EmailMessage()
    message["From"] = sender
    message["To"] = to
    message["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
        message["References"] = in_reply_to
    message.set_content(body)
    return base64.urlsafe_b64encode(message.as_bytes()).decode()
