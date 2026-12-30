"""Staff API. Tenant id is taken from the session cookie only."""

from contextlib import asynccontextmanager
from decimal import Decimal
from uuid import uuid4

import psycopg
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from northcrest_adapters.factory import build_runtime
from northcrest_agents.catalog import F1
from northcrest_agents.studio import studio_payload
from northcrest_agents.supervisor import JourneyRunner
from northcrest_core.visibility import redact_money
from northcrest_db.passwords import verify_password
from northcrest_db.repositories import (
    ContactRepository,
    DeskRepository,
    EventRepository,
    GraphEventRepository,
    LeadRepository,
    MessageRepository,
)
from northcrest_db.session import tenant_connection
from northcrest_team.errors import TeamForbidden
from northcrest_team.jobs import JobStatus
from northcrest_team.permissions import Action, StaffPolicy
from northcrest_tenancy.binding import bind_staff, reject_body_tenant
from psycopg.rows import dict_row
from pydantic import BaseModel

from northcrest_api.account_routes import router as account_router
from northcrest_api.application_routes import router as application_router
from northcrest_api.assistant_attachment_routes import router as assistant_attachment_router
from northcrest_api.assistant_routes import router as assistant_router
from northcrest_api.assistant_wiring import build_governance
from northcrest_api.auth import clear_session_cookie, issue_token, load_settings, read_session, set_session_cookie
from northcrest_api.auth_routes import router as auth_router
from northcrest_api.automation_routes import router as automation_router
from northcrest_api.avatar_routes import router as avatar_router
from northcrest_api.bank_feed_routes import router as bank_feed_router
from northcrest_api.billing_routes import router as billing_router
from northcrest_api.connection_routes import router as connection_router
from northcrest_api.connector_routes import router as connector_router
from northcrest_api.core_transfer_routes import router as core_transfer_router
from northcrest_api.device_routes import router as device_router
from northcrest_api.dispatch_routes import router as dispatch_router
from northcrest_api.docs_policy import ApiDocsPolicy
from northcrest_api.engine_routes import router as engine_router
from northcrest_api.feature_guard import FeatureGuard
from northcrest_api.feedback_routes import router as feedback_router
from northcrest_api.gmail_routes import router as gmail_router
from northcrest_api.governance_routes import router as governance_router
from northcrest_api.harness_routes import router as harness_router
from northcrest_api.health import HealthStatusFactory
from northcrest_api.home_routes import router as home_router
from northcrest_api.imap_routes import router as imap_router
from northcrest_api.import_routes import router as import_router
from northcrest_api.insights_routes import router as insights_router
from northcrest_api.intake_routes import router as intake_router
from northcrest_api.job_routes import router as job_router
from northcrest_api.mail_routes import router as mail_router
from northcrest_api.mail_webhook_routes import router as mail_webhook_router
from northcrest_api.marketing_routes import router as marketing_router
from northcrest_api.meta_ads_routes import router as meta_ads_router
from northcrest_api.observability_capture import ObservabilityCapture
from northcrest_api.observability_routes import router as observability_router
from northcrest_api.onboarding_routes import router as onboarding_router
from northcrest_api.outlook_routes import router as outlook_router
from northcrest_api.payment_routes import router as payment_router
from northcrest_api.platform_routes import router as platform_router
from northcrest_api.progress_routes import router as progress_router
from northcrest_api.rate_limit import clear as clear_rate_limit
from northcrest_api.rate_limit import normalize_email, record_failure, reject_if_blocked
from northcrest_api.sales_routes import router as sales_router
from northcrest_api.serialize import jsonable
from northcrest_api.sms_onboarding_routes import router as sms_onboarding_router
from northcrest_api.spend_routes import router as spend_router
from northcrest_api.subscription_routes import router as subscription_router
from northcrest_api.team_channel_routes import router as team_channel_router
from northcrest_api.team_routes import router as team_router
from northcrest_api.voice_routes import router as voice_router
from northcrest_api.workflow_routes import router as workflow_router

_docs = ApiDocsPolicy.from_environ().urls()


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    settings()
    yield


app = FastAPI(
    title="North Crest AI Business OS",
    docs_url=_docs.docs_url,
    redoc_url=_docs.redoc_url,
    openapi_url=_docs.openapi_url,
    lifespan=_lifespan,
)
app.include_router(account_router)
app.include_router(avatar_router)
app.include_router(auth_router)
app.include_router(assistant_attachment_router)
app.include_router(assistant_router)
app.include_router(billing_router)
app.include_router(dispatch_router)
app.include_router(gmail_router)
app.include_router(outlook_router)
app.include_router(imap_router)
app.include_router(mail_router)
app.include_router(mail_webhook_router)
app.include_router(governance_router)
app.include_router(workflow_router)
app.include_router(engine_router)
app.include_router(harness_router)
app.include_router(onboarding_router)
app.include_router(platform_router)
app.include_router(observability_router)
app.include_router(application_router)
app.include_router(sales_router)
app.include_router(spend_router)
app.include_router(insights_router)
app.include_router(import_router)
app.include_router(intake_router)
app.include_router(sms_onboarding_router)
app.include_router(bank_feed_router)
app.include_router(connection_router)
app.include_router(connector_router)
app.include_router(payment_router)
app.include_router(subscription_router)
app.include_router(voice_router)
app.include_router(progress_router)
app.include_router(core_transfer_router)
app.include_router(home_router)
app.include_router(marketing_router)
app.include_router(meta_ads_router)
app.include_router(device_router)
app.include_router(feedback_router)
app.include_router(automation_router)
app.include_router(team_router)
app.include_router(team_channel_router)
app.include_router(job_router)


@app.middleware("http")
async def gate_plan_features(request: Request, call_next):
    blocked = FeatureGuard().refusal(request)
    if blocked:
        return JSONResponse({"detail": blocked}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def capture_observability(request: Request, call_next):
    return await ObservabilityCapture().handle(request, call_next)


_POLICY = StaffPolicy()
_JOBS = JobStatus()
SETTINGS = None


class LoginBody(BaseModel):
    email: str
    password: str


class LeadBody(BaseModel):
    name: str
    phone: str
    email: str = ""
    problem: str
    postal_code: str = "89101"
    budget_amount: str = "200.00"
    timeline: str = "this_week"


def settings():
    global SETTINGS
    if SETTINGS is None:
        SETTINGS = load_settings()
    return SETTINGS


def current_user(request: Request):
    token = request.cookies.get("nc_session", "")
    session = read_session(token, settings().session_secret)
    if session is None:
        raise HTTPException(status_code=401, detail="Sign in required")
    trusted, version = _live_user(session.trusted.user_id)
    if version != session.session_version:
        raise HTTPException(status_code=401, detail="Sign in required")
    return trusted


def _live_user(user_id: str):
    with psycopg.connect(settings().database_url, row_factory=dict_row) as conn:
        row = conn.execute("SELECT * FROM app_session_user(%s::uuid)", (user_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Sign in required")
    trusted = bind_staff(
        tenant_id=str(row["tenant_id"]),
        user_id=str(row["user_id"]),
        role=str(row["role"]),
        full_name=str(row["full_name"] or ""),
    )
    return trusted, int(row.get("session_version") or 1)


def _require(role: str, action: Action) -> None:
    try:
        _POLICY.require(role, action)
    except TeamForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@app.get("/health")
def health() -> dict:
    return HealthStatusFactory().from_environ().payload()


@app.post("/v1/session/login")
def login(body: LoginBody, request: Request, response: Response) -> dict:
    email = normalize_email(body.email)
    reject_if_blocked(request, "login", email or "missing")
    with psycopg.connect(settings().database_url, row_factory=dict_row) as conn:
        row = conn.execute("SELECT * FROM app_authenticate(%s)", (body.email,)).fetchone()
    if row is None or not verify_password(body.password, row["password_hash"]):
        record_failure(request, "login", email or "missing")
        raise HTTPException(status_code=401, detail="Unknown email or password")
    clear_rate_limit(request, "login", email or "missing")
    trusted = bind_staff(
        tenant_id=str(row["tenant_id"]),
        user_id=str(row["user_id"]),
        role=row["role"],
        full_name=row["full_name"],
    )
    token = issue_token(trusted, settings().session_secret, session_version=int(row.get("session_version") or 1))
    set_session_cookie(response, request, token)
    return {"full_name": trusted.full_name, "role": trusted.role}


@app.post("/v1/session/logout")
def logout(request: Request, response: Response) -> dict:
    clear_session_cookie(response, request)
    return {"ok": True}


@app.get("/v1/me")
def me(request: Request) -> dict:
    user = current_user(request)
    from northcrest_db.avatar_store import AvatarStore
    from northcrest_db.entitlement_store import TenantEntitlementStore
    from northcrest_team.avatars import own_avatar_url

    with tenant_connection(settings().database_url, user.tenant_id) as conn:
        resolved = TenantEntitlementStore(conn).current()
        photo = AvatarStore(conn).stamp(user.user_id)
    return {
        "full_name": user.full_name,
        "role": user.role,
        "tenant_id": user.tenant_id,
        "plan_tier": resolved.plan_tier,
        "features": resolved.features(),
        "avatar_url": own_avatar_url(photo),
    }


@app.get("/v1/dashboard")
def dashboard(request: Request) -> dict:
    user = current_user(request)
    with tenant_connection(settings().database_url, user.tenant_id) as conn:
        desk = DeskRepository(conn)
        payload = {
            "counts": desk.counts(),
            "metrics": desk.metrics(),
            "activity": desk.activity(),
            "leads": desk.leads(),
        }
    if not _POLICY.allows(user.role, Action.READ_LEADS):
        payload["leads"] = []
    if not _POLICY.allows(user.role, Action.READ_FINANCIALS):
        payload["metrics"] = [redact_money(row, user.role) for row in payload["metrics"]]
        payload["counts"]["quotes_waiting"] = 0
    return jsonable(payload)


@app.get("/v1/studio")
def studio(request: Request) -> dict:
    current_user(request)
    return studio_payload()


@app.get("/v1/search")
def search(request: Request, q: str) -> dict:
    user = current_user(request)
    _require(user.role, Action.READ_LEADS)
    with tenant_connection(settings().database_url, user.tenant_id) as conn:
        found = DeskRepository(conn).search(q)
    return jsonable(found)


@app.get("/v1/leads")
def leads(request: Request) -> dict:
    user = current_user(request)
    _require(user.role, Action.READ_LEADS)
    with tenant_connection(settings().database_url, user.tenant_id) as conn:
        rows = DeskRepository(conn).leads()
    return jsonable({"items": rows})


@app.get("/v1/jobs")
def jobs(request: Request) -> dict:
    user = current_user(request)
    try:
        with tenant_connection(settings().database_url, user.tenant_id) as conn:
            rows = _JOBS.list_jobs(user.role, user.user_id, DeskRepository(conn))
    except TeamForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return jsonable({"items": rows})


@app.get("/v1/quotes")
def quotes(request: Request) -> dict:
    return _money_list(request, "quotes")


@app.get("/v1/invoices")
def invoices(request: Request) -> dict:
    return _money_list(request, "invoices")


@app.get("/v1/appointments")
def appointments(request: Request) -> dict:
    return _desk_list(request, "appointments")


@app.get("/v1/reviews")
def reviews(request: Request) -> dict:
    return _desk_list(request, "reviews")


@app.get("/v1/escalations")
def escalations(request: Request) -> dict:
    return _desk_list(request, "escalations")


@app.get("/v1/settings")
def get_settings(request: Request) -> dict:
    user = current_user(request)
    with tenant_connection(settings().database_url, user.tenant_id) as conn:
        row = DeskRepository(conn).settings()
    return jsonable(row)


@app.post("/v1/simulator/leads")
def simulate_lead(body: LeadBody, request: Request) -> dict:
    user = current_user(request)
    _require(user.role, Action.MANAGE_LEADS)
    tenant_id = reject_body_tenant(body.model_dump(), user)
    state = {
        "tenant_id": tenant_id,
        "name": body.name,
        "phone": body.phone,
        "email": body.email,
        "problem_description": body.problem,
        "postal_code": body.postal_code,
        "source": "simulator",
        "timeline": body.timeline,
        "budget_cents": int(Decimal(body.budget_amount) * 100),
        "decision_maker": True,
        "urgency": "standard",
        "tier_a_min": 70,
        "tier_b_min": 40,
        "lead_replied": True,
    }
    runtime = build_runtime().execute("intake")
    external_id = f"sim-{uuid4()}"
    with tenant_connection(settings().database_url, tenant_id) as conn:
        from northcrest_db.consent_records import ConsentRepository

        records = ConsentRepository(conn)
        state["sms_consent"] = records.granted("sms", body.phone)
        state["email_consent"] = records.granted("email", body.email)
        traced, events = JourneyRunner(build_governance(conn)).run(state, start=F1)
        contact = ContactRepository(conn).insert(body.name, body.phone, body.email, external_id)
        lead = LeadRepository(conn).insert(
            contact["id"],
            "simulator",
            "inbox",
            body.problem,
            body.postal_code,
            external_id,
            Decimal(body.budget_amount),
        )
        LeadRepository(conn).save_score(
            lead["id"],
            int(traced.get("lead_score") or 0),
            str(traced.get("tier") or "C"),
            list(traced.get("score_reasons") or []),
        )
        recorder = GraphEventRepository(conn)
        for event in events:
            recorder.record(event)
        allowed = records.granted("sms", body.phone)
        company = conn.execute("SELECT name FROM tenants WHERE id = app_tenant()").fetchone()
        MessageRepository(conn).insert(
            f"Hi {body.name}, {(company or {}).get('name') or 'we'} received your request about {body.problem}.",
            "outbound",
            "sms",
            not allowed,
            "" if allowed else "no_consent",
        )
        EventRepository(conn).insert("lead.created", {"lead_id": str(lead["id"]), "tier": traced.get("tier")})
    return jsonable(
        {
            "lead_id": lead["id"],
            "tier": traced.get("tier"),
            "score": traced.get("lead_score"),
            "trace": traced.get("trace"),
            "verifier_trace": traced.get("verifier_trace"),
            "policy_version": traced.get("policy_version"),
            "runtime": runtime,
        }
    )


def _desk_list(request: Request, name: str) -> dict:
    user = current_user(request)
    with tenant_connection(settings().database_url, user.tenant_id) as conn:
        rows = getattr(DeskRepository(conn), name)()
    return jsonable({"items": rows})


def _money_list(request: Request, name: str) -> dict:
    user = current_user(request)
    _require(user.role, Action.READ_FINANCIALS)
    with tenant_connection(settings().database_url, user.tenant_id) as conn:
        rows = [redact_money(row, user.role) for row in getattr(DeskRepository(conn), name)()]
    return jsonable({"items": rows})
