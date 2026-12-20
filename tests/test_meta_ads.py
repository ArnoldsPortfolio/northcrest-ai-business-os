"""Meta ads against a fake Meta: connect, choose account, pull results, report, and who may do what."""

import os
import urllib.parse
from datetime import datetime, timedelta, timezone

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from northcrest_adapters import meta_ads

os.environ.setdefault("NORTHCREST_ENV", "local")
os.environ.setdefault("SESSION_SECRET", "local-dev-only-change-me")
os.environ.setdefault("DATABASE_URL", "postgresql://northcrest_app:northcrest_app@localhost:5432/northcrest")
os.environ.setdefault("DATABASE_URL_MIGRATE", "postgresql://postgres:postgres@localhost:5432/northcrest")
os.environ.setdefault("DEMO_PASSWORD", "summit-peak-demo")

from northcrest_api import meta_ads_service  # noqa: E402
from northcrest_api.main import app  # noqa: E402

from staff_login import StaffLogin  # noqa: E402

MIGRATE = os.environ["DATABASE_URL_MIGRATE"]
OWNER = "jordan.hale@summitpeak.example"
DISPATCHER = "casey.nguyen@summitpeak.example"
TECH = "riley.brooks@summitpeak.example"


def _day(offset: int) -> str:
    return (datetime.now(timezone.utc).date() - timedelta(days=offset)).isoformat()


def _row(campaign, name, offset, spend, impressions, clicks, leads):
    actions = [{"action_type": "link_click", "value": str(clicks)}]
    if leads:
        actions.append({"action_type": "lead", "value": str(leads)})
    return {
        "campaign_id": campaign,
        "campaign_name": name,
        "date_start": _day(offset),
        "spend": spend,
        "impressions": impressions,
        "clicks": clicks,
        "actions": actions,
    }


class FakeMeta:
    def __init__(self) -> None:
        self.accounts = [{"account_id": "111", "name": "Summit Peak Ads", "currency": "USD"}]
        self.rows = [
            _row("c1", "Water Heater Promo", 1, "40.00", "4000", "80", 4),
            _row("c1", "Water Heater Promo", 2, "20.00", "2000", "40", 2),
            _row("c2", "Spring Tune-up", 1, "10.00", "1000", "10", 0),
        ]
        self.calls: list[str] = []
        self.requests: list[httpx.Request] = []
        self.error: dict | None = None
        self.second_page = False

    def handle(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        path = url.split("?")[0]
        self.calls.append(path)
        self.requests.append(request)
        if self.error:
            return httpx.Response(400, json={"error": self.error})
        query = dict(urllib.parse.parse_qsl(request.url.query.decode()))
        if path.endswith("/oauth/access_token"):
            if query.get("grant_type") == "fb_exchange_token":
                return httpx.Response(200, json={"access_token": "long-token", "expires_in": 5184000})
            return httpx.Response(200, json={"access_token": "short-token"})
        if path.endswith("/me/adaccounts"):
            return httpx.Response(200, json={"data": self.accounts})
        if path.endswith("/insights"):
            if self.second_page and query.get("after") == "2":
                return httpx.Response(200, json={"data": [_row("c3", "Page Two", 1, "5.00", "500", "5", 1)]})
            body = {"data": self.rows}
            if self.second_page:
                body["paging"] = {"next": f"{meta_ads.GRAPH}/act_111/insights?after=2&access_token=long-token"}
            return httpx.Response(200, json=body)
        return httpx.Response(404)


@pytest.fixture()
def meta(monkeypatch):
    fake = FakeMeta()
    monkeypatch.setattr(meta_ads_service, "HTTP", lambda: httpx.Client(transport=httpx.MockTransport(fake.handle)))
    monkeypatch.setenv("META_APP_ID", "app-1")
    monkeypatch.setenv("META_APP_SECRET", "app-secret")
    monkeypatch.setenv("CONNECTOR_SECRET", "a-long-private-phrase-for-tests")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://api.example.test")
    monkeypatch.setenv("WEB_BASE_URL", "https://desk.example.test")
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()
        if tenant is None:
            pytest.skip("seed data is not loaded")

        def wipe() -> None:
            conn.execute("DELETE FROM ad_metrics WHERE tenant_id = %s", (tenant[0],))
            conn.execute("DELETE FROM marketing_spend WHERE tenant_id = %s AND origin IN ('meta') ", (tenant[0],))
            conn.execute("DELETE FROM marketing_spend WHERE tenant_id = %s AND note = 'meta-test'", (tenant[0],))
            conn.execute("DELETE FROM crm_connections WHERE tenant_id = %s AND provider = 'meta_ads'", (tenant[0],))

        wipe()
        yield fake
        wipe()


def _login(email: str) -> TestClient:
    client = TestClient(app)
    assert client.post("/v1/session/login", json={"email": email, "password": StaffLogin().password_for(email)}).status_code == 200
    return client


def _connect(client: TestClient):
    url = client.post("/v1/ads/meta/start").json()["url"]
    state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    response = client.get("/v1/ads/meta/callback", params={"code": "good", "state": state}, follow_redirects=False)
    assert response.status_code == 303 and response.headers["location"].endswith("/marketing?metaads=connected"), response.headers


def test_start_asks_only_for_ads_read(meta) -> None:
    url = _login(OWNER).post("/v1/ads/meta/start").json()["url"]
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    assert url.startswith(meta_ads.AUTHORIZE) and query["scope"] == ["ads_read"]
    assert query["redirect_uri"] == ["https://api.example.test/v1/ads/meta/callback"]


def test_not_set_up_and_roles(meta, monkeypatch) -> None:
    owner = _login(OWNER)
    assert owner.get("/v1/ads/meta/status").json()["connected"] is False
    assert _login(DISPATCHER).get("/v1/ads/meta/status").status_code == 200
    assert _login(DISPATCHER).post("/v1/ads/meta/start").status_code == 403
    assert _login(TECH).get("/v1/ads/meta/status").status_code == 403
    from northcrest_db.platform_admin import PlatformAdminAccount

    admin = TestClient(app)
    admin.post("/v1/session/login", json={"email": PlatformAdminAccount.EMAIL, "password": StaffLogin().password_for(PlatformAdminAccount.EMAIL)})
    assert admin.get("/v1/ads/meta/status").status_code == 200
    assert admin.post("/v1/ads/meta/start").status_code == 403
    assert _login(TECH).get("/v1/ads/meta/report").status_code == 403
    monkeypatch.delenv("META_APP_ID")
    assert owner.get("/v1/ads/meta/status").json()["configured"] is False
    assert owner.post("/v1/ads/meta/start").status_code == 503


def test_callback_checks_state_and_handles_cancel(meta) -> None:
    owner = _login(OWNER)
    assert owner.get("/v1/ads/meta/callback", params={"code": "x", "state": "nope"}, follow_redirects=False).status_code == 400
    url = owner.post("/v1/ads/meta/start").json()["url"]
    state = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)["state"][0]
    cancelled = owner.get("/v1/ads/meta/callback", params={"error": "access_denied", "state": state}, follow_redirects=False)
    assert cancelled.headers["location"] == "https://desk.example.test/marketing?metaads=cancelled"


def test_connect_seals_the_token_picks_the_only_account_and_loads_results(meta) -> None:
    owner = _login(OWNER)
    _connect(owner)
    with psycopg.connect(MIGRATE) as conn:
        token = conn.execute("SELECT access_token FROM crm_connections WHERE provider = 'meta_ads' AND deleted_at IS NULL").fetchone()[0]
    assert token and "long-token" not in token
    state = owner.get("/v1/ads/meta/status")
    assert "long-token" not in state.text and token not in state.text and "app-secret" not in state.text
    body = state.json()
    assert body["connected"] is True and body["account"]["id"] == "111" and body["channel"] == "meta" and body["expired"] is False
    assert body["last_synced_at"]  # the background first pull ran
    proof = [r for r in meta.requests if str(r.url).endswith("/insights") or "/insights?" in str(r.url)][0].url.params["appsecret_proof"]
    assert len(proof) == 64


def test_report_totals_and_campaigns(meta) -> None:
    owner = _login(OWNER)
    _connect(owner)
    report = owner.get("/v1/ads/meta/report?days=30").json()
    assert report["totals"] == {"spend": "70.00", "impressions": 7000, "clicks": 130, "leads": 6, "ctr": "1.86", "cost_per_lead": "11.67"}
    names = [row["name"] for row in report["campaigns"]]
    assert names == ["Water Heater Promo", "Spring Tune-up"]
    promo = report["campaigns"][0]
    assert promo["spend"] == "60.00" and promo["leads"] == 6 and promo["cost_per_lead"] == "10.00" and promo["ctr"] == "2.00"
    assert report["campaigns"][1]["cost_per_lead"] is None and report["currency"] == "USD"
    daily = report["daily"]
    assert len(daily) == 30 and daily[-1]["day"] == _day(0) and daily[-1]["spend"] == "0.00"
    by_day = {row["day"]: row for row in daily}
    assert by_day[_day(1)]["spend"] == "50.00" and by_day[_day(1)]["clicks"] == 90 and by_day[_day(1)]["leads"] == 4
    assert by_day[_day(2)]["spend"] == "20.00" and by_day[_day(3)]["impressions"] == 0
    assert len(owner.get("/v1/ads/meta/report?days=7").json()["daily"]) == 7


def test_sync_twice_does_not_double_count_and_updates_changed_days(meta) -> None:
    owner = _login(OWNER)
    _connect(owner)
    assert owner.post("/v1/ads/meta/sync").status_code == 200
    assert owner.post("/v1/ads/meta/sync").status_code == 200
    assert owner.get("/v1/ads/meta/report").json()["totals"]["spend"] == "70.00"
    meta.rows[0] = _row("c1", "Water Heater Promo", 1, "45.00", "4000", "80", 4)  # Meta revised yesterday's spend
    owner.post("/v1/ads/meta/sync")
    assert owner.get("/v1/ads/meta/report").json()["totals"]["spend"] == "75.00"
    with psycopg.connect(MIGRATE) as conn:
        count = conn.execute("SELECT count(*) FROM marketing_spend WHERE origin = 'meta' AND deleted_at IS NULL").fetchone()[0]
    assert count == 3


def test_spend_feeds_cost_per_lead_on_sales(meta) -> None:
    owner = _login(OWNER)
    _connect(owner)
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = 'summit-peak'").fetchone()[0]
        contacts = []
        for index in range(3):
            contacts.append(
                conn.execute("INSERT INTO contacts (tenant_id, full_name) VALUES (%s, %s) RETURNING id", (tenant, f"Meta Test {index}")).fetchone()[0]
            )
        for contact in contacts:
            conn.execute(
                "INSERT INTO leads (tenant_id, contact_id, source, campaign, status, stage, problem, urgency) "
                "VALUES (%s, %s, 'meta', 'water heater promo', 'open', 'new', 'x', 'routine')",
                (tenant, contact),
            )
    try:
        spend = owner.get("/v1/spend").json()
        line = next(item for item in spend["ratios"] if item["campaign"] == "water heater promo")
        assert line["channel"] == "meta" and line["spend"] == "60.00" and line["leads"] == 3 and line["cost_per_lead"] == "20.00"
        assert any(entry["campaign"] == "water heater promo" for entry in spend["entries"])
    finally:
        with psycopg.connect(MIGRATE, autocommit=True) as conn:
            conn.execute("DELETE FROM leads WHERE contact_id IN (SELECT id FROM contacts WHERE full_name LIKE 'Meta Test %')")
            conn.execute("DELETE FROM contacts WHERE full_name LIKE 'Meta Test %'")


def test_choosing_an_account_and_lead_source_name(meta) -> None:
    meta.accounts = [{"account_id": "111", "name": "A", "currency": "USD"}, {"account_id": "222", "name": "B", "currency": "CAD"}]
    owner = _login(OWNER)
    _connect(owner)
    body = owner.get("/v1/ads/meta/status").json()
    assert body["account"] is None and len(body["accounts"]) == 2
    assert owner.post("/v1/ads/meta/sync").status_code == 502
    assert "Choose an ad account" in owner.get("/v1/ads/meta/status").json()["sync_error"]
    assert owner.post("/v1/ads/meta/account", json={"account_id": "999", "channel": "meta"}).status_code == 502
    assert owner.post("/v1/ads/meta/account", json={"account_id": "222", "channel": " Facebook "}).status_code == 200
    body = owner.get("/v1/ads/meta/status").json()
    assert body["account"]["currency"] == "CAD" and body["channel"] == "facebook" and body["sync_error"] == ""
    assert _login(DISPATCHER).post("/v1/ads/meta/account", json={"account_id": "111", "channel": "meta"}).status_code == 403
    assert {item["channel"] for item in owner.get("/v1/spend").json()["entries"] if item["note"] == "From Meta ads"} == {"facebook"}


def test_paging_is_followed_only_on_meta(meta) -> None:
    meta.second_page = True
    owner = _login(OWNER)
    _connect(owner)
    assert "Page Two" in [row["name"] for row in owner.get("/v1/ads/meta/report").json()["campaigns"]]
    meta.rows = []
    meta.second_page = False
    import northcrest_adapters.meta_ads as adapter

    def handle(request):
        return httpx.Response(200, json={"data": [], "paging": {"next": "https://evil.example/steal?access_token=x"}})

    with pytest.raises(adapter.MetaAdsError):
        cfg = adapter.MetaAdsConfig("a", "b", "c")
        adapter.insights(
            cfg, "tok", "111", datetime.now(timezone.utc).date(), datetime.now(timezone.utc).date(), httpx.Client(transport=httpx.MockTransport(handle))
        )


def test_expired_token_asks_to_reconnect_and_is_shown(meta) -> None:
    owner = _login(OWNER)
    _connect(owner)
    meta.error = {"code": 190, "message": "token has expired"}
    response = owner.post("/v1/ads/meta/sync")
    assert response.status_code == 409 and "Connect Meta ads again" in response.json()["detail"]
    assert "Connect Meta ads again" in owner.get("/v1/ads/meta/status").json()["sync_error"]
    meta.error = {"code": 17, "message": "rate"}
    assert owner.post("/v1/ads/meta/sync").status_code == 502
    meta.error = None
    with psycopg.connect(MIGRATE, autocommit=True) as conn:
        conn.execute("UPDATE crm_connections SET expires_at = now() - interval '1 day' WHERE provider = 'meta_ads' AND deleted_at IS NULL")
    assert owner.get("/v1/ads/meta/status").json()["expired"] is True
    assert owner.post("/v1/ads/meta/sync").status_code == 409


def test_disconnect_keeps_or_removes_results_and_never_touches_manual_spend(meta) -> None:
    owner = _login(OWNER)
    assert (
        owner.post("/v1/spend", json={"channel": "web", "campaign": "manual one", "spent_on": _day(1), "amount": "12.00", "note": "meta-test"}).status_code
        == 200
    )
    _connect(owner)
    assert _login(DISPATCHER).post("/v1/ads/meta/disconnect").status_code == 403
    assert owner.post("/v1/ads/meta/disconnect").status_code == 200
    assert owner.get("/v1/ads/meta/status").json()["connected"] is False
    assert owner.get("/v1/ads/meta/report").json()["totals"]["spend"] == "70.00"
    _connect(owner)
    assert owner.post("/v1/ads/meta/disconnect?forget=true").status_code == 200
    assert owner.get("/v1/ads/meta/report").json()["campaigns"] == []
    entries = owner.get("/v1/spend").json()["entries"]
    assert [e["campaign"] for e in entries if e["note"] == "meta-test"] == ["manual one"]
    assert not [e for e in entries if e["note"] == "From Meta ads"]


def test_parse_insight_handles_odd_values() -> None:
    parsed = meta_ads.parse_insight(
        {
            "campaign_id": "9",
            "date_start": "2026-12-01",
            "spend": "abc",
            "impressions": None,
            "clicks": "7",
            "actions": [{"action_type": "lead", "value": "2"}, {"action_type": "lead", "value": "x"}],
        }
    )
    assert str(parsed["spend"]) == "0.00" and parsed["impressions"] == 0 and parsed["clicks"] == 7 and parsed["leads"] == 2
