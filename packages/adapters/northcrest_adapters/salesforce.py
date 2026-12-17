"""Salesforce OAuth and a read of leads and contacts. Needs SALESFORCE_CLIENT_ID and SALESFORCE_CLIENT_SECRET from a connected app."""

import os
from dataclasses import dataclass
from urllib.parse import urlencode

from northcrest_adapters.oauth_http import get_json, post_form

NAME = "Salesforce"
AUTHORIZE = "https://login.salesforce.com/services/oauth2/authorize"
TOKEN = "https://login.salesforce.com/services/oauth2/token"
API = "v60.0"
LEADS = "SELECT Id, FirstName, LastName, Email, Phone, MobilePhone, Status, PostalCode, Company, Description FROM Lead ORDER BY CreatedDate DESC"
CONTACTS = "SELECT Id, FirstName, LastName, Email, Phone, MobilePhone, MailingPostalCode, Account.Name, Description FROM Contact ORDER BY CreatedDate DESC"


@dataclass(frozen=True)
class Config:
    client_id: str
    client_secret: str
    redirect_uri: str

    @classmethod
    def from_env(cls, base_url: str) -> "Config | None":
        client_id, secret = os.environ.get("SALESFORCE_CLIENT_ID", "").strip(), os.environ.get("SALESFORCE_CLIENT_SECRET", "").strip()
        if not (client_id and secret and base_url):
            return None
        return cls(client_id, secret, f"{base_url.rstrip('/')}/v1/connections/salesforce/callback")


def authorize_url(config: Config, state: str) -> str:
    query = {"response_type": "code", "client_id": config.client_id, "redirect_uri": config.redirect_uri, "scope": "api refresh_token", "state": state}
    return f"{AUTHORIZE}?{urlencode(query)}"


def _tokens(body: dict, keep_refresh: str = "") -> dict:
    return {
        "access_token": body["access_token"],
        "refresh_token": body.get("refresh_token", keep_refresh),
        "expires_in": 1800,
        "meta": {"instance_url": body.get("instance_url", "")},
    }


def exchange_code(config: Config, code: str, extra: dict) -> dict:
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": config.client_id,
        "client_secret": config.client_secret,
        "redirect_uri": config.redirect_uri,
    }
    return _tokens(post_form(TOKEN, form, NAME))


def refresh(config: Config, refresh_token: str) -> dict:
    form = {"grant_type": "refresh_token", "refresh_token": refresh_token, "client_id": config.client_id, "client_secret": config.client_secret}
    return _tokens(post_form(TOKEN, form, NAME), refresh_token)


def _query(token: str, instance: str, soql: str, limit: int) -> list[dict]:
    rows: list[dict] = []
    url, params = f"{instance}/services/data/{API}/query", {"q": soql}
    while url and len(rows) < limit:
        body = get_json(url, NAME, token, params)
        rows.extend(body.get("records", []))
        nxt = body.get("nextRecordsUrl")
        url, params = (f"{instance}{nxt}" if nxt else ""), None
    return rows[:limit]


def fetch_records(token: str, meta: dict, limit: int) -> list[dict]:
    """Leads and contacts as plain dicts. Leads carry a Status, which the import turns into a stage."""
    instance = str(meta.get("instance_url") or "").rstrip("/")
    if not instance.startswith("https://"):
        raise ValueError("Salesforce did not say which server holds your data. Connect again.")
    leads = [
        {
            "id": r["Id"],
            "first": r.get("FirstName"),
            "last": r.get("LastName"),
            "email": r.get("Email"),
            "phone": r.get("Phone") or r.get("MobilePhone"),
            "stage": r.get("Status"),
            "zip": r.get("PostalCode"),
            "notes": r.get("Company"),
            "message": r.get("Description"),
        }
        for r in _query(token, instance, LEADS, limit)
    ]
    room = max(0, limit - len(leads))
    contacts = [
        {
            "id": r["Id"],
            "first": r.get("FirstName"),
            "last": r.get("LastName"),
            "email": r.get("Email"),
            "phone": r.get("Phone") or r.get("MobilePhone"),
            "stage": "",
            "zip": r.get("MailingPostalCode"),
            "notes": (r.get("Account") or {}).get("Name"),
            "message": r.get("Description"),
        }
        for r in (_query(token, instance, CONTACTS, room) if room else [])
    ]
    return leads + contacts
