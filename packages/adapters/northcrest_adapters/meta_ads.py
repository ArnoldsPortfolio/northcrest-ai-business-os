"""Meta (Facebook and Instagram) ad results over the Marketing API. Read only: asks for the ads_read permission and nothing else.

Needs META_APP_ID and META_APP_SECRET from a Meta app. Meta's sign-in gives a short token; it is traded for one that lasts about 60 days.
There is no refresh: when it ends, the owner connects again. Error text never includes a token or the app secret.
"""

import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

import httpx

VERSION = "v21.0"
GRAPH = f"https://graph.facebook.com/{VERSION}"
AUTHORIZE = f"https://www.facebook.com/{VERSION}/dialog/oauth"
SCOPES = ["ads_read"]
PAGES = 10
RECONNECT_CODES = {102, 190}
SLOW_CODES = {4, 17, 32, 613, 80000, 80003, 80004}


class MetaAdsError(Exception):
    """A Meta call failed. Safe to show a person. `reconnect` means the sign-in no longer works."""

    def __init__(self, message: str, reconnect: bool = False) -> None:
        super().__init__(message)
        self.reconnect = reconnect


@dataclass(frozen=True)
class MetaAdsConfig:
    app_id: str
    app_secret: str
    redirect_uri: str

    @classmethod
    def from_env(cls, base_url: str) -> "MetaAdsConfig | None":
        app_id = os.environ.get("META_APP_ID", "").strip()
        secret = os.environ.get("META_APP_SECRET", "").strip()
        if not (app_id and secret and base_url):
            return None
        return cls(app_id, secret, f"{base_url.rstrip('/')}/v1/ads/meta/callback")


def authorize_url(config: MetaAdsConfig, state: str) -> str:
    query = {"client_id": config.app_id, "redirect_uri": config.redirect_uri, "response_type": "code", "scope": ",".join(SCOPES), "state": state}
    return f"{AUTHORIZE}?{urlencode(query)}"


def _http(client: httpx.Client | None) -> httpx.Client:
    return client or httpx.Client(timeout=30)


def _proof(config: MetaAdsConfig, token: str) -> str:
    return hmac.new(config.app_secret.encode(), token.encode(), hashlib.sha256).hexdigest()


def _fail(response: httpx.Response) -> MetaAdsError:
    try:
        error = response.json().get("error", {})
    except ValueError:
        error = {}
    code = int(error.get("code") or 0)
    if code in RECONNECT_CODES or response.status_code == 401:
        return MetaAdsError("Meta sign-in ended. Connect Meta ads again.", reconnect=True)
    if code in SLOW_CODES or response.status_code == 429:
        return MetaAdsError("Meta asked us to slow down. Try again in a few minutes.")
    if code == 200 or response.status_code == 403:
        return MetaAdsError("Meta would not share ad results. Connect again and accept the ads permission.", reconnect=True)
    return MetaAdsError("Meta could not do that.")


def _get(client: httpx.Client | None, url: str, params: dict | None) -> dict:
    try:
        response = _http(client).get(url, params=params)
    except httpx.HTTPError as exc:
        raise MetaAdsError("Meta could not be reached. Try again in a minute.") from exc
    if response.status_code != 200:
        raise _fail(response)
    return response.json()


def exchange_code(config: MetaAdsConfig, code: str, client: httpx.Client | None = None) -> dict:
    """Trade the sign-in code for a token, then for the long-lived one. Returns the token and seconds until it ends."""
    short = _get(
        client,
        f"{GRAPH}/oauth/access_token",
        {"client_id": config.app_id, "client_secret": config.app_secret, "redirect_uri": config.redirect_uri, "code": code},
    )
    long = _get(
        client,
        f"{GRAPH}/oauth/access_token",
        {"grant_type": "fb_exchange_token", "client_id": config.app_id, "client_secret": config.app_secret, "fb_exchange_token": short["access_token"]},
    )
    return {"access_token": long["access_token"], "expires_in": int(long.get("expires_in") or 60 * 24 * 3600)}


def ad_accounts(config: MetaAdsConfig, token: str, client: httpx.Client | None = None) -> list[dict]:
    found = _get(
        client,
        f"{GRAPH}/me/adaccounts",
        {"fields": "account_id,name,currency", "limit": 100, "access_token": token, "appsecret_proof": _proof(config, token)},
    )
    return [
        {"id": str(item["account_id"]), "name": str(item.get("name") or item["account_id"]), "currency": str(item.get("currency") or "")}
        for item in found.get("data", [])
    ]


def _money(value: object) -> Decimal:
    try:
        return max(Decimal(str(value or "0")), Decimal("0")).quantize(Decimal("0.01"))
    except InvalidOperation:
        return Decimal("0.00")


def _whole(value: object) -> int:
    try:
        return max(int(float(str(value or "0"))), 0)
    except ValueError:
        return 0


def parse_insight(row: dict) -> dict:
    """One day of one campaign. Leads are Meta's own count of lead actions."""
    leads = sum(_whole(action.get("value")) for action in row.get("actions") or [] if action.get("action_type") == "lead")
    return {
        "campaign_id": str(row["campaign_id"]),
        "campaign_name": str(row.get("campaign_name") or "").strip(),
        "day": date.fromisoformat(str(row["date_start"])),
        "spend": _money(row.get("spend")),
        "impressions": _whole(row.get("impressions")),
        "clicks": _whole(row.get("clicks")),
        "leads": leads,
    }


def insights(config: MetaAdsConfig, token: str, account_id: str, since: date, until: date, client: httpx.Client | None = None) -> list[dict]:
    """Daily results per campaign for the dates given, following Meta's pages up to a limit."""
    params: dict | None = {
        "level": "campaign",
        "time_increment": 1,
        "fields": "campaign_id,campaign_name,spend,impressions,clicks,actions",
        "time_range": json.dumps({"since": since.isoformat(), "until": until.isoformat()}),
        "limit": 200,
        "access_token": token,
        "appsecret_proof": _proof(config, token),
    }
    url = f"{GRAPH}/act_{account_id}/insights"
    found: list[dict] = []
    for _ in range(PAGES):
        page = _get(client, url, params)
        found += [parse_insight(row) for row in page.get("data", [])]
        url = page.get("paging", {}).get("next") or ""
        if not url:
            break
        if not url.startswith("https://graph.facebook.com/"):
            raise MetaAdsError("Meta sent an unexpected address, so the results were not read.")
        params = None
    return found
