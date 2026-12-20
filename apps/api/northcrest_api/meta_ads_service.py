"""Meta ads for the Marketing screen: connect, pull daily campaign results, report.

The long-lived token is sealed with CONNECTOR_SECRET in `crm_connections` (provider `meta_ads`) and is never returned by any route.
Everything else about the connection (accounts, the chosen account, the lead-source name, last sync) lives in its `meta` column.
"""

import os
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import httpx
from northcrest_adapters import meta_ads
from northcrest_adapters.meta_ads import MetaAdsConfig, MetaAdsError
from northcrest_core.sealed import SealError, seal, unseal
from northcrest_db.connection_store import ConnectionStore
from northcrest_db.meta_ads_store import MetaAdsStore
from northcrest_db.spend_store import SpendStore
from northcrest_spend.ratios import SpendRatios
from psycopg import Connection

PROVIDER = "meta_ads"
DEFAULT_CHANNEL = "meta"
SYNC_DAYS = 30
STALE_HOURS = 6

# Tests swap this for a fake Meta. In production it stays None and the adapter uses a real client.
HTTP: Callable[[], httpx.Client | None] = lambda: None  # noqa: E731


def config(base_url: str) -> MetaAdsConfig | None:
    return MetaAdsConfig.from_env(base_url or os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/") or "http://localhost")


def connect(conn: Connection, user_id: str, cfg: MetaAdsConfig, tokens: dict) -> None:
    """Save the sign-in and the ad accounts Meta lists. With exactly one account it is chosen for the owner."""
    accounts = meta_ads.ad_accounts(cfg, tokens["access_token"], HTTP())
    only = accounts[0] if len(accounts) == 1 else None
    previous = (ConnectionStore(conn).one(PROVIDER) or {}).get("meta") or {}
    ConnectionStore(conn).save(
        PROVIDER,
        seal(tokens["access_token"]),
        "",
        tokens["expires_in"],
        "Meta ads",
        user_id,
        {
            "accounts": accounts,
            "account_id": only["id"] if only else (previous.get("account_id") if _has(accounts, previous.get("account_id")) else ""),
            "channel": previous.get("channel") or DEFAULT_CHANNEL,
            "last_synced_at": "",
            "sync_error": "",
        },
    )


def _has(accounts: list[dict], account_id: str | None) -> bool:
    return any(item["id"] == account_id for item in accounts)


def status(conn: Connection) -> dict:
    row = ConnectionStore(conn).one(PROVIDER)
    if row is None:
        return {"connected": False}
    meta = row["meta"] or {}
    chosen = next((item for item in meta.get("accounts", []) if item["id"] == meta.get("account_id")), None)
    return {
        "connected": True,
        "accounts": meta.get("accounts", []),
        "account": chosen,
        "channel": meta.get("channel") or DEFAULT_CHANNEL,
        "last_synced_at": meta.get("last_synced_at") or None,
        "sync_error": meta.get("sync_error") or "",
        "expires_at": row["expires_at"],
        "expired": bool(row["expires_at"] and row["expires_at"] <= datetime.now(timezone.utc)),
    }


def choose(conn: Connection, account_id: str, channel: str) -> None:
    store = ConnectionStore(conn)
    row = store.one(PROVIDER)
    if row is None:
        raise MetaAdsError("Meta ads is not connected.", reconnect=True)
    meta = dict(row["meta"] or {})
    if account_id and not _has(meta.get("accounts", []), account_id):
        raise MetaAdsError("That ad account is not one Meta shared. Connect again to refresh the list.")
    cleaned = channel.strip().lower()[:60]
    if not cleaned:
        raise MetaAdsError("Enter the lead source name Meta leads arrive under, such as meta.")
    store.set_meta(PROVIDER, {**meta, "account_id": account_id or meta.get("account_id", ""), "channel": cleaned})


def disconnect(conn: Connection, forget: bool) -> None:
    ConnectionStore(conn).remove(PROVIDER)
    if forget:
        MetaAdsStore(conn).clear()


def _write(conn: Connection, meta: dict, **changes) -> None:
    ConnectionStore(conn).set_meta(PROVIDER, {**meta, **changes})


def sync(conn: Connection, cfg: MetaAdsConfig, days: int = SYNC_DAYS) -> int:
    """Pull the last `days` days. A failure is written on the connection so the screen shows it, then raised."""
    store = ConnectionStore(conn)
    row = store.one(PROVIDER)
    if row is None:
        raise MetaAdsError("Meta ads is not connected.", reconnect=True)
    meta = dict(row["meta"] or {})
    try:
        if not meta.get("account_id"):
            raise MetaAdsError("Choose an ad account first.")
        if row["expires_at"] and row["expires_at"] <= datetime.now(timezone.utc):
            raise MetaAdsError("Meta sign-in ended. Connect Meta ads again.", reconnect=True)
        try:
            token = unseal(row["access_token"])
        except SealError as exc:
            raise MetaAdsError(str(exc), reconnect=True) from exc
        today = datetime.now(timezone.utc).date()
        found = meta_ads.insights(cfg, token, meta["account_id"], today - timedelta(days=days - 1), today, HTTP())
        saved = MetaAdsStore(conn).save(found, meta.get("channel") or DEFAULT_CHANNEL)
    except MetaAdsError as exc:
        _write(conn, meta, sync_error=str(exc)[:300])
        conn.commit()  # the caller's connection rolls back when an error is raised; the saved reason must stay
        raise
    _write(conn, meta, last_synced_at=datetime.now(timezone.utc).isoformat(), sync_error="")
    return saved


def is_stale(state: dict) -> bool:
    if not state.get("connected") or not state.get("account") or state.get("expired"):
        return False
    when = state.get("last_synced_at")
    if not when:
        return True
    return datetime.now(timezone.utc) - datetime.fromisoformat(when) > timedelta(hours=STALE_HOURS)


def _series(found: list[dict], start: date, days: int) -> list[dict]:
    """Every day in the range, with zeros where Meta reported nothing, so a chart has no gaps."""
    by_day = {row["day"]: row for row in found}
    out = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        row = by_day.get(day)
        out.append(
            {
                "day": day.isoformat(),
                "spend": f"{Decimal(row['spend']):.2f}" if row else "0.00",
                "impressions": int(row["impressions"]) if row else 0,
                "clicks": int(row["clicks"]) if row else 0,
                "leads": int(row["leads"]) if row else 0,
            }
        )
    return out


def report(conn: Connection, days: int) -> dict:
    end = datetime.now(timezone.utc).date()
    start = end - timedelta(days=days - 1)
    state = status(conn)
    campaigns = MetaAdsStore(conn).campaigns(start, end)
    spend = sum(float(item["spend"]) for item in campaigns)
    clicks = sum(item["clicks"] for item in campaigns)
    impressions = sum(item["impressions"] for item in campaigns)
    leads = sum(item["leads"] for item in campaigns)
    channel = state.get("channel") or DEFAULT_CHANNEL
    store = SpendStore(conn)
    rows = [row for row in store.between(start, end) if str(row["channel"]).lower() == channel]
    return {
        "days": days,
        "start": start,
        "end": end,
        "currency": (state.get("account") or {}).get("currency", ""),
        "channel": channel,
        "totals": {
            "spend": f"{spend:.2f}",
            "impressions": impressions,
            "clicks": clicks,
            "leads": leads,
            "ctr": f"{clicks / impressions * 100:.2f}" if impressions else None,
            "cost_per_lead": f"{spend / leads:.2f}" if leads else None,
        },
        "campaigns": campaigns,
        "daily": _series(MetaAdsStore(conn).daily(start, end), start, days),
        "ratios": SpendRatios().summarize(rows, store.leads()),
    }
