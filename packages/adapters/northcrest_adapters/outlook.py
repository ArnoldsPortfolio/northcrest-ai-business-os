"""Outlook over Microsoft sign-in and Microsoft Graph. Needs MICROSOFT_CLIENT_ID and MICROSOFT_CLIENT_SECRET from an Entra app registration.

Reads with Mail.Read and sends with Mail.Send. Nothing else is asked for. Error text never includes a token, a secret or a message body.
"""

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx

from northcrest_adapters.gmail import GmailError, html_to_text

AUTHORIZE = "https://login.microsoftonline.com/common/oauth2/v2.0/authorize"
TOKEN = "https://login.microsoftonline.com/common/oauth2/v2.0/token"
API = "https://graph.microsoft.com/v1.0/me"
SCOPES = ["offline_access", "User.Read", "Mail.Read", "Mail.Send"]
FOLDERS = ("inbox", "sentitems")
DAYS = 30
PER_FOLDER = 50
BODY_LIMIT = 19000
SELECT = "id,conversationId,subject,from,toRecipients,receivedDateTime,body,internetMessageId,isDraft"


class OutlookError(GmailError):
    """An Outlook call failed. Safe to show a person. `reconnect` means the sign-in no longer works."""


@dataclass(frozen=True)
class OutlookConfig:
    client_id: str
    client_secret: str
    redirect_uri: str

    @classmethod
    def from_env(cls, base_url: str) -> "OutlookConfig | None":
        client_id = os.environ.get("MICROSOFT_CLIENT_ID", "").strip()
        secret = os.environ.get("MICROSOFT_CLIENT_SECRET", "").strip()
        if not (client_id and secret and base_url):
            return None
        return cls(client_id, secret, f"{base_url.rstrip('/')}/v1/mail/outlook/callback")


def authorize_url(config: OutlookConfig, state: str) -> str:
    query = {
        "client_id": config.client_id,
        "response_type": "code",
        "redirect_uri": config.redirect_uri,
        "response_mode": "query",
        "scope": " ".join(SCOPES),
        "prompt": "select_account",
        "state": state,
    }
    return f"{AUTHORIZE}?{urlencode(query)}"


def _http(client: httpx.Client | None) -> httpx.Client:
    return client or httpx.Client(timeout=30)


def _token(config: OutlookConfig, form: dict, client: httpx.Client | None) -> dict:
    data = {"client_id": config.client_id, "client_secret": config.client_secret, "scope": " ".join(SCOPES), **form}
    try:
        response = _http(client).post(TOKEN, data=data)
    except httpx.HTTPError as exc:
        raise OutlookError("Microsoft could not be reached. Try again in a minute.") from exc
    if response.status_code != 200:
        raise OutlookError("Microsoft did not accept the sign-in. Connect Outlook again.", reconnect=True)
    body = response.json()
    return {"access_token": body["access_token"], "refresh_token": body.get("refresh_token", ""), "expires_in": int(body.get("expires_in", 3600))}


def exchange_code(config: OutlookConfig, code: str, client: httpx.Client | None = None) -> dict:
    return _token(config, {"grant_type": "authorization_code", "redirect_uri": config.redirect_uri, "code": code}, client)


def refresh(config: OutlookConfig, refresh_token: str, client: httpx.Client | None = None) -> dict:
    """Microsoft hands back a new refresh token each time; the caller must store it."""
    return _token(config, {"grant_type": "refresh_token", "refresh_token": refresh_token}, client)


class OutlookClient:
    def __init__(self, access_token: str, client: httpx.Client | None = None) -> None:
        # Immutable ids keep a message's id the same when it moves from Drafts to Sent Items, so a sent reply is never stored twice.
        self._headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/json", "Prefer": 'IdType="ImmutableId"'}
        self._client = _http(client)

    def _call(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = self._client.request(method, f"{API}{path}", headers=self._headers, **kwargs)
        except httpx.HTTPError as exc:
            raise OutlookError("Outlook could not be reached. Try again in a minute.") from exc
        if response.status_code == 401:
            raise OutlookError("Outlook sign-in expired. Connect Outlook again.", reconnect=True)
        if response.status_code == 403:
            raise OutlookError("Microsoft would not allow that. Connect Outlook again and accept both permissions.", reconnect=True)
        if response.status_code == 429:
            raise OutlookError("Outlook asked us to slow down. Try again in a few minutes.")
        if response.status_code not in (200, 201, 202, 204):
            raise OutlookError("Outlook could not do that.")
        return response.json() if response.content else {}

    def address(self) -> str:
        found = self._call("GET", "", params={"$select": "mail,userPrincipalName"})
        return str(found.get("mail") or found.get("userPrincipalName") or "").strip().lower()

    def recent_messages(self) -> list[dict]:
        """Inbox and Sent Items from the last 30 days, newest first."""
        since = (datetime.now(timezone.utc) - timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        found: list[dict] = []
        for folder in FOLDERS:
            params = {
                "$filter": f"receivedDateTime ge {since}",
                "$orderby": "receivedDateTime desc",
                "$top": PER_FOLDER,
                "$select": SELECT,
                "$expand": "attachments($select=name)",
            }
            found += self._call("GET", f"/mailFolders/{folder}/messages", params=params).get("value", [])
        return found

    def reply(self, message_id: str, body: str) -> str:
        """Reply to one message: make the draft, put the text in it, send it. Returns the id the sent copy keeps."""
        draft = self._call("POST", f"/messages/{message_id}/createReply")
        draft_id = str(draft["id"])
        self._call("PATCH", f"/messages/{draft_id}", json={"body": {"contentType": "text", "content": body}})
        self._call("POST", f"/messages/{draft_id}/send")
        return draft_id


def _person(entry: dict | None) -> tuple[str, str]:
    mail = (entry or {}).get("emailAddress", {})
    return str(mail.get("name") or "").strip(), str(mail.get("address") or "").strip().lower()


def parse_message(message: dict, account_address: str) -> dict:
    """One Graph message in the shape the inbox stores."""
    name, sender = _person(message.get("from"))
    outgoing = sender == account_address.lower()
    to_name, to_address = _person((message.get("toRecipients") or [None])[0])
    body = message.get("body") or {}
    content = str(body.get("content") or "")
    text = html_to_text(content) if str(body.get("contentType", "")).lower() == "html" else content.strip()
    when = datetime.fromisoformat(str(message["receivedDateTime"]).replace("Z", "+00:00"))
    return {
        "id": message["id"],
        "direction": "out" if outgoing else "in",
        "from_name": name,
        "from_email": sender,
        "to_email": to_address if outgoing else account_address.lower(),
        "other_name": to_name if outgoing else name,
        "other_email": to_address if outgoing else sender,
        "subject": str(message.get("subject") or "").strip() or "(no subject)",
        "rfc_message_id": str(message.get("internetMessageId") or "").strip(),
        "body": (text.replace("\r\n", "\n") or "(no text)")[:BODY_LIMIT],
        "attachments": [str(item["name"]) for item in message.get("attachments") or [] if item.get("name")],
        "sent_at": when,
    }


def parse_conversations(messages: list[dict], account_address: str) -> list[dict]:
    """Group messages by Microsoft's conversation id. The version changes whenever a message is added."""
    groups: dict[str, list[dict]] = {}
    for message in messages:
        if message.get("isDraft") or not message.get("conversationId"):
            continue
        groups.setdefault(message["conversationId"], []).append(parse_message(message, account_address))
    found = []
    for key, items in groups.items():
        items.sort(key=lambda item: item["sent_at"])
        found.append({"id": key, "version": f"{len(items)}:{items[-1]['id']}", "messages": items})
    return found
