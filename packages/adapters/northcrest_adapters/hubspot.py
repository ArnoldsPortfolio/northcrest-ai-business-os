"""HubSpot OAuth and contact export. Needs HUBSPOT_CLIENT_ID and HUBSPOT_CLIENT_SECRET from a HubSpot developer app."""

import os
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

AUTHORIZE = "https://app.hubspot.com/oauth/authorize"
TOKEN = "https://api.hubapi.com/oauth/v1/token"
CONTACTS = "https://api.hubapi.com/crm/v3/objects/contacts"
SCOPE = "crm.objects.contacts.read"
PROPERTIES = "firstname,lastname,email,phone,mobilephone,hs_lead_status,lifecyclestage,zip,company,message"
PAGE = 100


class HubspotError(Exception):
    """A HubSpot call failed. The text never includes a token or secret."""


@dataclass(frozen=True)
class HubspotConfig:
    client_id: str
    client_secret: str
    redirect_uri: str

    @classmethod
    def from_env(cls, base_url: str) -> "HubspotConfig | None":
        client_id = os.environ.get("HUBSPOT_CLIENT_ID", "").strip()
        secret = os.environ.get("HUBSPOT_CLIENT_SECRET", "").strip()
        if not (client_id and secret and base_url):
            return None
        return cls(client_id, secret, f"{base_url.rstrip('/')}/v1/connections/hubspot/callback")


def authorize_url(config: HubspotConfig, state: str) -> str:
    return f"{AUTHORIZE}?" + urlencode({"client_id": config.client_id, "redirect_uri": config.redirect_uri, "scope": SCOPE, "state": state})


def _token(config: HubspotConfig, form: dict) -> dict:
    data = {"client_id": config.client_id, "client_secret": config.client_secret, **form}
    try:
        response = httpx.post(TOKEN, data=data, timeout=20)
    except httpx.HTTPError as exc:
        raise HubspotError("HubSpot could not be reached. Try again in a minute.") from exc
    if response.status_code != 200:
        raise HubspotError("HubSpot did not accept the sign-in. Connect again.")
    body = response.json()
    return {"access_token": body["access_token"], "refresh_token": body.get("refresh_token", ""), "expires_in": int(body.get("expires_in", 1800))}


def exchange_code(config: HubspotConfig, code: str) -> dict:
    return _token(config, {"grant_type": "authorization_code", "redirect_uri": config.redirect_uri, "code": code})


def refresh(config: HubspotConfig, refresh_token: str) -> dict:
    return _token(config, {"grant_type": "refresh_token", "refresh_token": refresh_token})


def fetch_contacts(access_token: str, limit: int) -> list[dict]:
    """Every contact's properties, newest page after page, up to limit."""
    found: list[dict] = []
    after = ""
    headers = {"Authorization": f"Bearer {access_token}"}
    while len(found) < limit:
        params = {"limit": PAGE, "properties": PROPERTIES}
        if after:
            params["after"] = after
        try:
            response = httpx.get(CONTACTS, params=params, headers=headers, timeout=30)
        except httpx.HTTPError as exc:
            raise HubspotError("HubSpot could not be reached. Try again in a minute.") from exc
        if response.status_code == 401:
            raise HubspotError("HubSpot sign-in expired. Connect again.")
        if response.status_code != 200:
            raise HubspotError("HubSpot could not give us the contacts.")
        body = response.json()
        for row in body.get("results", []):
            found.append({"id": row.get("id", ""), **(row.get("properties") or {})})
        after = ((body.get("paging") or {}).get("next") or {}).get("after", "")
        if not after:
            break
    return found[:limit]
