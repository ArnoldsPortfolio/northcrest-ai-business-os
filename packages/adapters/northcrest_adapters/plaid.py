"""Plaid bank feed through Plaid's hosted sign-in page. Needs PLAID_CLIENT_ID and PLAID_SECRET (PLAID_ENV=sandbox or production).

The person signs in to their bank on Plaid's page, never ours. We keep only a sealed access token and read transactions.
"""

import os
from dataclasses import dataclass

import httpx

from northcrest_adapters.oauth_http import ConnectorError

NAME = "Plaid"
HOSTS = {"sandbox": "https://sandbox.plaid.com", "production": "https://production.plaid.com"}


@dataclass(frozen=True)
class Config:
    client_id: str
    secret: str
    host: str
    redirect_uri: str

    @classmethod
    def from_env(cls, base_url: str) -> "Config | None":
        client_id, secret = os.environ.get("PLAID_CLIENT_ID", "").strip(), os.environ.get("PLAID_SECRET", "").strip()
        if not (client_id and secret and base_url):
            return None
        host = HOSTS.get(os.environ.get("PLAID_ENV", "sandbox").strip().lower(), HOSTS["sandbox"])
        return cls(client_id, secret, host, f"{base_url.rstrip('/')}/v1/bank-feed/callback")


def _call(config: Config, path: str, body: dict) -> dict:
    try:
        response = httpx.post(f"{config.host}{path}", json={"client_id": config.client_id, "secret": config.secret, **body}, timeout=30)
    except httpx.HTTPError as exc:
        raise ConnectorError("Plaid could not be reached. Try again in a minute.") from exc
    if response.status_code != 200:
        raise ConnectorError("Plaid could not do that. Try connecting the bank again.")
    return response.json()


def hosted_link(config: Config, user_id: str, company: str, return_url: str) -> dict:
    """A link token and the web address of Plaid's own sign-in page."""
    made = _call(
        config,
        "/link/token/create",
        {
            "client_name": company[:30] or "North Crest",
            "language": "en",
            "country_codes": ["US"],
            "products": ["transactions"],
            "user": {"client_user_id": user_id},
            "hosted_link": {"completion_redirect_uri": return_url},
        },
    )
    return {"link_token": made["link_token"], "url": made.get("hosted_link_url", "")}


def public_token(config: Config, link_token: str) -> str:
    body = _call(config, "/link/token/get", {"link_token": link_token})
    for session in body.get("link_sessions") or []:
        for item in (session.get("results") or {}).get("item_add_results") or []:
            if item.get("public_token"):
                return str(item["public_token"])
    raise ConnectorError("The bank sign-in was not finished. Try again.")


def exchange(config: Config, public: str) -> str:
    return str(_call(config, "/item/public_token/exchange", {"public_token": public})["access_token"])


def sync(config: Config, access_token: str, cursor: str = "") -> dict:
    """New transactions since the cursor. Returns {added: [...], cursor}. Plaid counts money out as positive; callers flip the sign."""
    added: list[dict] = []
    while True:
        body = _call(config, "/transactions/sync", {"access_token": access_token, **({"cursor": cursor} if cursor else {})})
        added.extend(body.get("added") or [])
        cursor = str(body.get("next_cursor") or cursor)
        if not body.get("has_more"):
            return {"added": added, "cursor": cursor}


def statement_text(transactions: list[dict]) -> str:
    """The plain 'date, description, amount' lines the bank import already reads. Pending items wait until they settle."""
    lines = []
    for item in transactions:
        if item.get("pending"):
            continue
        description = " ".join(str(item.get("merchant_name") or item.get("name") or "Bank transaction").replace(",", " ").split())
        lines.append(f"{item['date']}, {description}, {-float(item['amount']):.2f}")
    return "\n".join(lines)
