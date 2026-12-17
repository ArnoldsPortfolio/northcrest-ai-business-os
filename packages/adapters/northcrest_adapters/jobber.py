"""Jobber OAuth and a read of clients through Jobber's GraphQL API. Needs JOBBER_CLIENT_ID and JOBBER_CLIENT_SECRET from a Jobber developer app."""

import os
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from northcrest_adapters.oauth_http import ConnectorError, post_form

NAME = "Jobber"
AUTHORIZE = "https://api.getjobber.com/api/oauth/authorize"
TOKEN = "https://api.getjobber.com/api/oauth/token"
GRAPHQL = "https://api.getjobber.com/api/graphql"
VERSION = "2025-01-20"
PAGE = 50
QUERY = """
query Clients($after: String) {
  clients(first: 50, after: $after) {
    nodes { id firstName lastName companyName emails { address primary } phones { number primary } billingAddress { postalCode } }
    pageInfo { hasNextPage endCursor }
  }
}
"""


@dataclass(frozen=True)
class Config:
    client_id: str
    client_secret: str
    redirect_uri: str

    @classmethod
    def from_env(cls, base_url: str) -> "Config | None":
        client_id, secret = os.environ.get("JOBBER_CLIENT_ID", "").strip(), os.environ.get("JOBBER_CLIENT_SECRET", "").strip()
        if not (client_id and secret and base_url):
            return None
        return cls(client_id, secret, f"{base_url.rstrip('/')}/v1/connections/jobber/callback")


def authorize_url(config: Config, state: str) -> str:
    return f"{AUTHORIZE}?" + urlencode({"response_type": "code", "client_id": config.client_id, "redirect_uri": config.redirect_uri, "state": state})


def _tokens(body: dict) -> dict:
    return {"access_token": body["access_token"], "refresh_token": body.get("refresh_token", ""), "expires_in": 3300, "meta": {}}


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
    return _tokens(post_form(TOKEN, form, NAME))


def _primary(items: list[dict], key: str) -> str:
    best = next((item for item in items or [] if item.get("primary")), (items or [{}])[0] if items else {})
    return str(best.get(key) or "")


def fetch_records(token: str, meta: dict, limit: int) -> list[dict]:
    rows: list[dict] = []
    after = None
    headers = {"Authorization": f"Bearer {token}", "X-JOBBER-GRAPHQL-VERSION": VERSION, "Content-Type": "application/json"}
    while len(rows) < limit:
        try:
            response = httpx.post(GRAPHQL, json={"query": QUERY, "variables": {"after": after}}, headers=headers, timeout=30)
        except httpx.HTTPError as exc:
            raise ConnectorError("Jobber could not be reached. Try again in a minute.") from exc
        if response.status_code == 401:
            raise ConnectorError("Jobber sign-in expired. Connect again.")
        data = (response.json().get("data") or {}).get("clients") if response.status_code == 200 else None
        if data is None:
            raise ConnectorError("Jobber could not give us the clients.")
        for node in data.get("nodes", []):
            rows.append(
                {
                    "id": node.get("id", ""),
                    "first": node.get("firstName"),
                    "last": node.get("lastName"),
                    "email": _primary(node.get("emails"), "address"),
                    "phone": _primary(node.get("phones"), "number"),
                    "stage": "",
                    "zip": (node.get("billingAddress") or {}).get("postalCode"),
                    "notes": node.get("companyName"),
                    "message": "",
                }
            )
        info = data.get("pageInfo") or {}
        if not info.get("hasNextPage"):
            break
        after = info.get("endCursor")
    return rows[:limit]
