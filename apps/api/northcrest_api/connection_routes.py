"""One-click CRM connections and the setup checklist. Tokens are sealed; secrets are never returned."""

import base64
import hashlib
import hmac
import json
import os
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from northcrest_adapters.hubspot import HubspotConfig, HubspotError, authorize_url, exchange_code, fetch_contacts, refresh
from northcrest_core.sealed import SealError, seal, sealing_ready, unseal
from northcrest_db.connection_store import ConnectionStore
from northcrest_db.session import tenant_connection
from northcrest_imports.access import MANAGERS
from northcrest_imports.crm import hubspot_csv
from northcrest_imports.fields import ROW_CAP

from northcrest_api.intake_routes import _base_url
from northcrest_api.serialize import jsonable

router = APIRouter(tags=["connections"])
STATE_MINUTES = 10
PROVIDERS = {"hubspot": "HubSpot"}


def _secret() -> bytes:
    from northcrest_api.main import settings

    return settings().session_secret.encode()


def sign_state(tenant_id: str, user_id: str, provider: str, now: float | None = None, link: str = "") -> str:
    data = {"t": tenant_id, "u": user_id, "p": provider, "x": int((now or time.time()) + STATE_MINUTES * 60)}
    if link:
        data["l"] = link
    body = json.dumps(data, separators=(",", ":"))
    payload = base64.urlsafe_b64encode(body.encode()).decode().rstrip("=")
    return f"{payload}.{hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()}"


def read_state(state: str, now: float | None = None) -> dict | None:
    payload, _, signature = state.partition(".")
    good = hmac.new(_secret(), payload.encode(), hashlib.sha256).hexdigest()
    if not payload or not hmac.compare_digest(signature, good):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except ValueError:
        return None
    return data if int(data.get("x", 0)) >= (now or time.time()) else None


def _dsn() -> str:
    from northcrest_api.main import settings

    return settings().database_url


def _owner(request: Request):
    from northcrest_api.main import current_user

    user = current_user(request)
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Only an owner can connect or disconnect accounts")
    return user


def _office(request: Request):
    from northcrest_api.main import current_user

    user = current_user(request)
    if user.role not in MANAGERS:
        raise HTTPException(status_code=403, detail="Only an owner or a dispatcher can use connections")
    return user


def _hubspot(request: Request) -> HubspotConfig:
    config = HubspotConfig.from_env(_base_url(request))
    if config is None:
        raise HTTPException(status_code=503, detail="HubSpot is not set up for this app yet. Export a file from HubSpot instead.")
    if not sealing_ready():
        raise HTTPException(status_code=503, detail="Connections cannot be stored until CONNECTOR_SECRET is set.")
    return config


@router.get("/v1/connections")
def connections(request: Request) -> dict:
    user = _office(request)
    ready = HubspotConfig.from_env(_base_url(request)) is not None and sealing_ready()
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        linked = ConnectionStore(conn).connected()
    from northcrest_api.connector_routes import provider_status

    known = [{"provider": key, "name": name, "configured": ready} for key, name in PROVIDERS.items()] + provider_status(request)
    items = [{**item, "connected": item["provider"] in linked, "connected_at": linked.get(item["provider"], {}).get("created_at")} for item in known]
    return jsonable({"items": items})


@router.post("/v1/connections/hubspot/start")
def start(request: Request) -> dict:
    user = _owner(request)
    config = _hubspot(request)
    return {"url": authorize_url(config, sign_state(user.tenant_id, user.user_id, "hubspot"))}


@router.get("/v1/connections/hubspot/callback")
def callback(request: Request, code: str = "", state: str = "", error: str = "") -> RedirectResponse:
    web = os.environ.get("WEB_BASE_URL", "").strip().rstrip("/") or _base_url(request)
    trusted = read_state(state)
    if trusted is None or trusted.get("p") != "hubspot":
        raise HTTPException(status_code=400, detail="That sign-in link expired. Start the connection again.")
    if error or not code:
        return RedirectResponse(f"{web}/import?connected=cancelled", status_code=303)
    config = _hubspot(request)
    try:
        tokens = exchange_code(config, code)
    except HubspotError:
        return RedirectResponse(f"{web}/import?connected=failed", status_code=303)
    with tenant_connection(_dsn(), str(trusted["t"])) as conn:
        ConnectionStore(conn).save("hubspot", seal(tokens["access_token"]), seal(tokens["refresh_token"]), tokens["expires_in"], "HubSpot", str(trusted["u"]))
    return RedirectResponse(f"{web}/import?connected=hubspot", status_code=303)


@router.post("/v1/connections/hubspot/disconnect")
def disconnect(request: Request) -> dict:
    user = _owner(request)
    with tenant_connection(_dsn(), user.tenant_id) as conn:
        ConnectionStore(conn).remove("hubspot")
    return {"message": "HubSpot disconnected. Contacts already imported stay."}


@router.get("/v1/connections/hubspot/export")
def export(request: Request) -> Response:
    """The connected account's contacts as the CSV a person would export, ready for the same checks."""
    user = _office(request)
    config = _hubspot(request)
    try:
        with tenant_connection(_dsn(), user.tenant_id) as conn:
            store = ConnectionStore(conn)
            row = store.one("hubspot")
            if row is None:
                raise HTTPException(status_code=409, detail="HubSpot is not connected yet.")
            token = unseal(row["access_token"])
            if row["expires_at"] is not None and row["expires_at"].timestamp() < time.time() + 60:
                fresh = refresh(config, unseal(row["refresh_token"]))
                store.update_tokens("hubspot", seal(fresh["access_token"]), seal(fresh["refresh_token"]) if fresh["refresh_token"] else "", fresh["expires_in"])
                token = fresh["access_token"]
        records = fetch_contacts(token, ROW_CAP)
    except (HubspotError, SealError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return Response(hubspot_csv(records), media_type="text/csv")


def _env(names: list[str], optional: tuple[str, ...] = ()) -> list[dict]:
    return [{"name": name, "set": bool(os.environ.get(name, "").strip()), "optional": name in optional} for name in names]


def _ready(env: list[dict]) -> bool:
    return all(item["set"] for item in env if not item["optional"])


@router.get("/v1/setup/status")
def setup_status(request: Request) -> dict:
    _office(request)
    base = _base_url(request)
    texting = _env(["SIGNALWIRE_PROJECT_ID", "SIGNALWIRE_API_TOKEN", "SIGNALWIRE_SPACE", "SIGNALWIRE_SIGNING_KEY", "PUBLIC_BASE_URL"])
    meta = _env(["META_APP_SECRET", "META_VERIFY_TOKEN", "META_PAGE_ACCESS_TOKEN", "PUBLIC_BASE_URL"])
    hubspot = _env(["HUBSPOT_CLIENT_ID", "HUBSPOT_CLIENT_SECRET", "CONNECTOR_SECRET", "PUBLIC_BASE_URL"])
    gmail = _env(["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "CONNECTOR_SECRET", "PUBLIC_BASE_URL"])
    outlook = _env(["MICROSOFT_CLIENT_ID", "MICROSOFT_CLIENT_SECRET", "CONNECTOR_SECRET", "PUBLIC_BASE_URL"])
    imap = _env(["CONNECTOR_SECRET"])
    meta_ads = _env(["META_APP_ID", "META_APP_SECRET", "CONNECTOR_SECRET", "PUBLIC_BASE_URL"])
    push = _env(["APNS_KEY_ID", "APNS_TEAM_ID", "APNS_KEY_P8", "APNS_BUNDLE_ID", "APNS_ENV"], ("APNS_ENV",))
    items = [
        {
            "id": "signalwire",
            "name": "Texting (SignalWire)",
            "purpose": "Send and receive texts with leads.",
            "env": texting,
            "ready": _ready(texting),
            "urls": [
                {"label": "Incoming texts", "value": f"{base}/v1/webhooks/signalwire/sms"},
                {"label": "Delivery receipts", "value": f"{base}/v1/webhooks/signalwire/status"},
            ],
            "steps": [
                "Create a SignalWire account and buy or port a number.",
                "Register your business and campaign for carrier approval (A2P 10DLC), or verify a toll-free number.",
                "Add the project ID, API token, space name and signing key to Railway as the variables listed here.",
                "Paste the two web addresses below into the number's messaging settings in SignalWire.",
                "In Settings, Phone & SMS, get a number or enter an existing sending number, then turn on the automatic texts you want.",
            ],
        },
        {
            "id": "voice",
            "name": "Phone receptionist (SignalWire Voice)",
            "purpose": "Answer calls with an automated receptionist that saves the caller as a lead, and connects a live person.",
            "env": texting,
            "ready": _ready(texting),
            "urls": [
                {"label": "When a call comes in", "value": f"{base}/v1/webhooks/signalwire/voice"},
                {"label": "Call status updates", "value": f"{base}/v1/webhooks/signalwire/voice/status"},
            ],
            "steps": [
                "Use the same SignalWire number as texting (a number with voice turned on).",
                "In SignalWire, open the number, and under Voice set the incoming call webhook (POST) to the first address below.",
                "Set the call status callback to the second address below.",
                "In Settings, Phone & SMS, open Phone receptionist, enter the number calls should transfer to, set your open hours, and turn it on.",
                "Call the number from your own phone and check that the lead appears in Sales.",
            ],
        },
        {
            "id": "meta",
            "name": "Facebook and Instagram lead ads (Meta)",
            "purpose": "Bring leads from Meta lead forms straight into Sales.",
            "env": meta,
            "ready": _ready(meta),
            "urls": [{"label": "Webhook address", "value": f"{base}/v1/webhooks/meta"}],
            "steps": [
                "Create a Meta developer app and link your Business account and Facebook Page.",
                "Ask for the permissions leads_retrieval, pages_manage_metadata, pages_show_list and pages_read_engagement.",
                "Finish Meta business verification and app review.",
                "Add the app secret, a verify token you invent, and a long-lived Page access token to Railway.",
                "In the app's webhook settings, subscribe the Page to leadgen with the address below and your verify token.",
                "In Settings, Lead sources, add the Page ID.",
            ],
        },
        {
            "id": "hubspot",
            "name": "HubSpot one-click connect",
            "purpose": "Pull contacts from HubSpot in the import wizard without exporting a file.",
            "env": hubspot,
            "ready": _ready(hubspot),
            "urls": [{"label": "Redirect address for the HubSpot app", "value": f"{base}/v1/connections/hubspot/callback"}],
            "steps": [
                "Create a HubSpot developer app and give it the scope crm.objects.contacts.read.",
                "Add the redirect address below to the app.",
                "Add the client ID and client secret to Railway, plus CONNECTOR_SECRET: any long random phrase, kept private.",
            ],
        },
        {
            "id": "gmail",
            "name": "Gmail (email dashboard)",
            "purpose": "Read recent Gmail conversations in the Email screen and send replies from your own address.",
            "env": gmail,
            "ready": _ready(gmail),
            "urls": [{"label": "Redirect address for the Google OAuth client", "value": f"{base}/v1/mail/gmail/callback"}],
            "steps": [
                "In Google Cloud Console, create a project, turn on the Gmail API, and set up the OAuth consent screen.",
                "Add the scopes gmail.readonly and gmail.send. Google treats both as sensitive or restricted.",
                "In Testing mode, add each Gmail address that will connect as a test user (100 at most). Sign-ins expire after 7 days.",
                "Create an OAuth client (type Web application) and add the redirect address below.",
                "Add the client ID and secret to Railway as GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET, plus CONNECTOR_SECRET.",
                "Going past Testing mode needs Google's app verification and a paid yearly security assessment. Not started here.",
            ],
        },
        {
            "id": "outlook",
            "name": "Outlook (email dashboard)",
            "purpose": "Read recent Outlook conversations in the Email screen and send replies from your own address.",
            "env": outlook,
            "ready": _ready(outlook),
            "urls": [{"label": "Redirect address for the Microsoft app", "value": f"{base}/v1/mail/outlook/callback"}],
            "steps": [
                "In the Microsoft Entra admin center, open App registrations and create a new registration.",
                "Choose accounts in any organizational directory and personal Microsoft accounts.",
                "Add the redirect address below as a Web redirect.",
                "Under API permissions, add the delegated Microsoft Graph permissions Mail.Read, Mail.Send, User.Read and offline_access.",
                "Under Certificates and secrets, create a client secret and note its expiry date.",
                "Add the application (client) ID and the secret value to Railway as MICROSOFT_CLIENT_ID and MICROSOFT_CLIENT_SECRET, plus CONNECTOR_SECRET.",
                "Some work accounts need a Microsoft admin to approve the app before staff can connect.",
            ],
        },
        {
            "id": "imap",
            "name": "Other email (IMAP and SMTP)",
            "purpose": "Connect any mailbox that is not Gmail or Outlook, such as a hosting provider's or Fastmail or iCloud.",
            "env": imap,
            "ready": _ready(imap),
            "urls": [],
            "steps": [
                "Add CONNECTOR_SECRET to Railway: any long random phrase, kept private. It encrypts the saved mailbox password.",
                "At your mail provider, create an app password for this app. Do not use the main account password.",
                "On the Email screen, choose Connect another mailbox. Enter the address, the app password, and the provider's IMAP and SMTP servers.",
                "Only encrypted ports are allowed: 993 or 143 for receiving, 465 or 587 for sending.",
            ],
        },
        {
            "id": "meta_ads",
            "name": "Meta ads results (Marketing)",
            "purpose": "Show spend, clicks and leads per Meta campaign on the Marketing screen, and fill in ad spend for cost per lead.",
            "env": meta_ads,
            "ready": _ready(meta_ads),
            "urls": [{"label": "Valid OAuth redirect address for the Meta app", "value": f"{base}/v1/ads/meta/callback"}],
            "steps": [
                "In Meta for Developers, use the same app as lead ads or create one, and add the Facebook Login product.",
                "Add the redirect address below under Facebook Login, Valid OAuth Redirect URIs.",
                "Request the ads_read permission. Meta needs app review, and business verification for ad accounts you do not own.",
                "Add the app ID and app secret to Railway as META_APP_ID and META_APP_SECRET, plus CONNECTOR_SECRET.",
                "On Marketing, choose Connect Meta ads, then the ad account. Until the app is approved only people with a role on the app can connect.",
                "The sign-in lasts about 60 days. After that, connect again.",
            ],
        },
    ]
    more = [
        (
            "salesforce",
            "Salesforce one-click connect",
            "Pull leads and contacts from Salesforce in the import wizard.",
            ["SALESFORCE_CLIENT_ID", "SALESFORCE_CLIENT_SECRET", "CONNECTOR_SECRET", "PUBLIC_BASE_URL"],
            "/v1/connections/salesforce/callback",
            [
                "In Salesforce Setup, create a Connected App with OAuth on and the scopes api and refresh_token.",
                "Use the callback address below as the app's callback URL.",
                "Add the consumer key and secret to Railway as SALESFORCE_CLIENT_ID and SALESFORCE_CLIENT_SECRET, plus CONNECTOR_SECRET.",
            ],
        ),
        (
            "jobber",
            "Jobber one-click connect",
            "Pull clients from Jobber in the import wizard.",
            ["JOBBER_CLIENT_ID", "JOBBER_CLIENT_SECRET", "CONNECTOR_SECRET", "PUBLIC_BASE_URL"],
            "/v1/connections/jobber/callback",
            [
                "Create an app in the Jobber Developer Center and allow read access to clients.",
                "Add the callback address below as the app's OAuth callback URL.",
                "Add the client ID and secret to Railway as JOBBER_CLIENT_ID and JOBBER_CLIENT_SECRET, plus CONNECTOR_SECRET.",
            ],
        ),
        (
            "quickbooks",
            "QuickBooks",
            "Send invoices and their payments to your QuickBooks books. Nothing in QuickBooks is edited or deleted.",
            ["QUICKBOOKS_CLIENT_ID", "QUICKBOOKS_CLIENT_SECRET", "CONNECTOR_SECRET", "PUBLIC_BASE_URL", "QUICKBOOKS_ENV"],
            "/v1/connections/quickbooks/callback",
            [
                "Create an app at developer.intuit.com with the Accounting scope.",
                "Add the redirect address below to the app's keys.",
                "Add the client ID and secret to Railway as QUICKBOOKS_CLIENT_ID and QUICKBOOKS_CLIENT_SECRET, plus CONNECTOR_SECRET.",
                "Set QUICKBOOKS_ENV to sandbox while testing, and leave it unset for your real books.",
            ],
        ),
        (
            "plaid",
            "Bank feed (Plaid)",
            "Pull settled bank transactions straight into bank matching.",
            ["PLAID_CLIENT_ID", "PLAID_SECRET", "CONNECTOR_SECRET", "PUBLIC_BASE_URL", "PLAID_ENV"],
            "/v1/bank-feed/callback",
            [
                "Create a Plaid account and get your client ID and secret from the dashboard.",
                "In the dashboard, add the redirect address below under Allowed redirect URIs.",
                "Add PLAID_CLIENT_ID and PLAID_SECRET to Railway, plus CONNECTOR_SECRET. Set PLAID_ENV to sandbox while testing, production when live.",
            ],
        ),
    ]
    for key, label, purpose, names, path, steps in more:
        env = _env(names, ("PLAID_ENV", "QUICKBOOKS_ENV"))
        items.append(
            {
                "id": key,
                "name": label,
                "purpose": purpose,
                "env": env,
                "ready": _ready(env),
                "urls": [{"label": "Redirect address", "value": f"{base}{path}"}],
                "steps": steps,
            }
        )
    stripe = _env(
        [
            "STRIPE_SECRET_KEY",
            "STRIPE_WEBHOOK_SECRET",
            "PUBLIC_BASE_URL",
            "STRIPE_PRICE_TIER_1",
            "STRIPE_PRICE_TIER_2",
            "STRIPE_PRICE_TIER_3",
        ],
        ("STRIPE_PRICE_TIER_1", "STRIPE_PRICE_TIER_2", "STRIPE_PRICE_TIER_3"),
    )
    items.append(
        {
            "id": "stripe",
            "name": "Card payments (Stripe)",
            "purpose": "Let customers pay an invoice by card, and let the owner subscribe to Starter, Growth, or Pro.",
            "env": stripe,
            "ready": _ready(stripe),
            "urls": [{"label": "Webhook address", "value": f"{base}/v1/webhooks/stripe"}],
            "steps": [
                "Create a Stripe account and finish activating it with your business details.",
                "In Stripe, Developers, API keys, copy the secret key and add it to Railway as STRIPE_SECRET_KEY.",
                "Add the webhook address below. Send checkout.session.completed, invoice.payment_failed, and subscription created, updated, and deleted.",
                "Copy that webhook's signing secret into Railway as STRIPE_WEBHOOK_SECRET.",
                "Add the Price ids for Starter, Growth, and Pro as STRIPE_PRICE_TIER_1, STRIPE_PRICE_TIER_2, and STRIPE_PRICE_TIER_3.",
                "In Stripe, turn on the customer billing portal so owners can change card, plan, and cancellation.",
                "Send an invoice with Online payment on and pay it with Stripe's test card 4242 4242 4242 4242.",
            ],
        }
    )
    items.append(
        {
            "id": "push",
            "name": "iPhone app notifications (Apple)",
            "purpose": "Push new leads and texts to owners' and dispatchers' phones.",
            "env": push,
            "ready": _ready(push),
            "urls": [],
            "steps": [
                "Join the Apple Developer Program and create the app's identifier, with Push Notifications turned on.",
                "In Apple's Keys section create an APNs key and download the .p8 file once. Note its Key ID and your Team ID.",
                "Add APNS_KEY_ID, APNS_TEAM_ID, APNS_BUNDLE_ID (the app's identifier) and APNS_KEY_P8 (the whole file's text) to Railway.",
                "Set APNS_ENV to sandbox while testing from Xcode, and leave it unset for TestFlight and the App Store.",
                "In Settings, Phone notifications, press Send a test.",
            ],
        }
    )
    return {"items": items}
