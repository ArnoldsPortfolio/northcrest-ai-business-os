"""Local demo data. Fictional people only. Idempotent on tenant slug."""

import os
from datetime import date
from decimal import Decimal

import psycopg
from northcrest_contracts.legal import LEGAL_PLACEHOLDER
from psycopg.rows import dict_row

from northcrest_db.passwords import hash_password
from northcrest_db.platform_admin import PlatformAdminAccount
from northcrest_db.repositories import ContactRepository, EventRepository, LeadRepository
from northcrest_db.seed_billing import seed_billing
from northcrest_db.session import set_tenant
from northcrest_db.showcase import seed_showcase

_CONFIG = {
    "quiet_hours": {"start": "21:00", "end": "08:00"},
    "recording_enabled": False,
    "disclosure": LEGAL_PLACEHOLDER,
    "score_tiers": {"a": 70, "b": 40},
    "quote": {
        "margin_floor_bps": 2500,
        "approval_threshold_cents": 50000,
        "deposit_cents": 10000,
    },
    "write_off_limit_cents": 7500,
    "telephony": "mock",
    "vendor_spend_cents": 0,
    "technicians_see_invoice_totals": False,
    "service_zips": ["89101", "89102", "89109", "89117"],
}


def seed(migrate_dsn: str, password: str, admin: PlatformAdminAccount | None = None) -> None:
    with psycopg.connect(migrate_dsn, row_factory=dict_row) as conn:
        if not _slug_exists(conn, "summit-peak"):
            account = admin if admin is not None else PlatformAdminAccount.from_environ()
            summit = _insert_tenant(conn, "summit-peak", "Summit Peak Home Services", _CONFIG)
            red = _insert_tenant(conn, "red-mesa", "Red Mesa Plumbing", _CONFIG)
            platform = _insert_tenant(conn, "north-crest", "North Crest Ventures", _CONFIG)
            riley = _staff(conn, summit, password)
            _staff_red(conn, red, password)
            _user(conn, platform, account.email, account.full_name, "platform_admin", account.password)
            _pipeline(conn, summit, riley)
            _pipeline_collision(conn, red)
            _metrics_and_activity(conn, summit)
            _modules(conn, summit, "summit-peak")
            _modules(conn, red, "red-mesa")
            _modules(conn, platform, "north-crest")
            _skip_client_setup(conn, summit)
            _skip_client_setup(conn, red)
            _skip_client_setup(conn, platform)
        _ensure_code_workflows(conn)
        _ensure_showcase(conn)


def _ensure_showcase(conn: psycopg.Connection) -> None:
    """Fill the demo desks with lived-in data. Each company is filled once and only if it is empty."""
    for slug in ("north-crest", "summit-peak"):
        row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
        if row is not None:
            seed_showcase(conn, str(row["id"]))


_MODULE_KEYS = tuple(f"F{number}" for number in range(2, 24))
_SUMMIT_ON = frozenset({"F2", "F4", "F5", "F12", "F19"})


def _modules(conn: psycopg.Connection, tenant_id: str, slug: str) -> None:
    for key in _MODULE_KEYS:
        enabled = slug == "summit-peak" and key in _SUMMIT_ON
        conn.execute(
            """
            INSERT INTO tenant_workflow_modules (tenant_id, module_key, enabled)
            VALUES (%s, %s, %s)
            ON CONFLICT (tenant_id, module_key) DO NOTHING
            """,
            (tenant_id, key, enabled),
        )


def _skip_client_setup(conn: psycopg.Connection, tenant_id: str) -> None:
    """Demo companies already have a desk. A later company with no row sees first-run setup."""
    conn.execute(
        """
        INSERT INTO client_onboarding (tenant_id, status)
        VALUES (%s, 'skipped')
        ON CONFLICT (tenant_id) DO NOTHING
        """,
        (tenant_id,),
    )


def _ensure_code_workflows(conn: psycopg.Connection) -> None:
    from northcrest_workflows.spec import code_keys, load_seeded_spec

    tenants = conn.execute("SELECT id FROM tenants").fetchall()
    for tenant in tenants:
        for key in code_keys():
            spec, digest = load_seeded_spec(key)
            _ensure_one_spec(conn, str(tenant["id"]), spec.key, spec.name, digest, spec.model_dump(mode="json"))


def _ensure_one_spec(conn: psycopg.Connection, tenant_id: str, key: str, name: str, digest: str, spec: dict) -> None:
    import json

    found = conn.execute(
        """
        SELECT w.id
        FROM tenant_workflows w
        JOIN workflow_spec_versions v ON v.workflow_id = w.id AND v.deleted_at IS NULL
        WHERE w.tenant_id = %s AND w.deleted_at IS NULL AND v.spec->>'key' = %s
        LIMIT 1
        """,
        (tenant_id, key),
    ).fetchone()
    if found is not None:
        return
    row = conn.execute(
        """
        INSERT INTO tenant_workflows (tenant_id, name, status, revision)
        VALUES (%s, %s, 'draft', 1)
        RETURNING id
        """,
        (tenant_id, name),
    ).fetchone()
    conn.execute(
        """
        INSERT INTO workflow_spec_versions (tenant_id, workflow_id, version, content_hash, spec)
        VALUES (%s, %s, 1, %s, %s::jsonb)
        """,
        (tenant_id, row["id"], digest, json.dumps(spec)),
    )


def _slug_exists(conn: psycopg.Connection, slug: str) -> bool:
    row = conn.execute("SELECT id FROM tenants WHERE slug = %s", (slug,)).fetchone()
    return row is not None


def _insert_tenant(conn: psycopg.Connection, slug: str, name: str, config: dict) -> str:
    import json

    row = conn.execute(
        """
        INSERT INTO tenants (slug, name, timezone, vertical, config, go_live)
        VALUES (%s, %s, 'America/Los_Angeles', 'home_services', %s::jsonb, %s)
        RETURNING id
        """,
        (slug, name, json.dumps(config), slug == "summit-peak"),
    ).fetchone()
    tenant_id = str(row["id"])
    plan = "tier_3" if slug in ("summit-peak", "red-mesa", "north-crest") else "pilot"
    conn.execute(
        """
        INSERT INTO tenant_entitlements (tenant_id, plan_tier)
        VALUES (%s, %s)
        ON CONFLICT (tenant_id) DO UPDATE SET plan_tier = EXCLUDED.plan_tier, updated_at = now()
        """,
        (tenant_id, plan),
    )
    return tenant_id


def _user(conn, tenant_id: str, email: str, name: str, role: str, password: str) -> str:
    set_tenant(conn, tenant_id)
    row = conn.execute(
        """
        INSERT INTO users (tenant_id, email, full_name, role, password_hash)
        VALUES (app_tenant(), %s, %s, %s, %s)
        RETURNING id
        """,
        (email, name, role, hash_password(password)),
    ).fetchone()
    return str(row["id"])


def _staff(conn, tenant_id: str, password: str) -> str:
    _user(conn, tenant_id, "jordan.hale@summitpeak.example", "Jordan Hale", "owner", password)
    _user(conn, tenant_id, "casey.nguyen@summitpeak.example", "Casey Nguyen", "dispatcher", password)
    return _user(conn, tenant_id, "riley.brooks@summitpeak.example", "Riley Brooks", "technician", password)


def _staff_red(conn, tenant_id: str, password: str) -> None:
    _user(conn, tenant_id, "taylor.ortiz@redmesa.example", "Taylor Ortiz", "owner", password)


def _pipeline(conn, tenant_id: str, riley_user_id: str) -> None:
    set_tenant(conn, tenant_id)
    contacts = ContactRepository(conn)
    leads = LeadRepository(conn)
    morgan = contacts.insert("Morgan Ellis", "7025550101", "morgan.ellis@example.com", "ext-morgan")
    avery = contacts.insert("Avery Chen", "7025550142", "avery.chen@example.com", "ext-avery")
    parker = contacts.insert("Parker Singh", "7025550190", "parker.singh@example.com", "ext-parker")
    leads.insert(morgan["id"], "web", "summer-ac", "AC not cooling", "89101", "lead-morgan", Decimal("240.00"))
    leads.insert(avery["id"], "call", "emergency", "Water heater leaking", "89109", "lead-avery", Decimal("900.00"))
    tech = _technician(conn, "Riley Brooks", ["hvac", "electrical"], riley_user_id)
    quinn = _technician(conn, "Quinn Alvarez", ["plumbing"], None)
    visit = _appointment(conn, morgan["id"], tech, "AC diagnostic", "booked", 2)
    _job(conn, morgan["id"], tech, "AC not cooling", "scheduled", visit)
    _job(conn, avery["id"], quinn, "Water heater", "quoted", None)
    _appointment(conn, avery["id"], quinn, "Water heater look", "booked", 26)
    _meeting(conn)
    _goal(conn)
    _quote(conn, avery["id"], "Water heater replacement", Decimal("6800.00"), "needs_review", True)
    _quote(conn, morgan["id"], "AC diagnostic", Decimal("89.00"), "accepted", False)
    _invoice(conn, parker["id"], Decimal("420.00"), Decimal("420.00"), "day_7")
    _invoice(conn, morgan["id"], Decimal("89.00"), Decimal("0.00"), "paid")
    owner = conn.execute("SELECT id FROM users WHERE email = 'jordan.hale@summitpeak.example'").fetchone()
    if owner is not None:
        seed_billing(conn, str(owner["id"]))
    _review(conn, parker["id"], 5, "public_link_sent")
    _review(conn, avery["id"], 2, "recovery_open")
    conn.execute(
        """
        INSERT INTO escalation_tasks (tenant_id, reason, priority, status, summary)
        VALUES (app_tenant(), 'emergency', 1, 'open', 'Possible gas smell reported by a caller')
        """
    )
    conn.execute(
        """
        INSERT INTO phone_numbers (tenant_id, e164, purpose)
        VALUES (app_tenant(), '+17025550100', 'main')
        """
    )
    conn.execute(
        """
        INSERT INTO channel_keys (tenant_id, key_id, secret, kind)
        VALUES (app_tenant(), 'summit-form', 'local-form-secret', 'web_form')
        """
    )
    conn.execute(
        """
        INSERT INTO catalog_items (tenant_id, sku, name, unit_price, unit_cost, qty_min, qty_max)
        VALUES
          (app_tenant(), 'AC-DIAG', 'AC diagnostic', 89.00, 20.00, 1, 3),
          (app_tenant(), 'AC-REPL', 'System replacement', 6800.00, 4000.00, 1, 2)
        """
    )
    for code in ("89101", "89102", "89109", "89117"):
        conn.execute(
            "INSERT INTO service_areas (tenant_id, postal_code) VALUES (app_tenant(), %s)",
            (code,),
        )
    EventRepository(conn).insert("tenant.seeded", {"slug": "summit-peak"})
    _consent(conn, "7025550101", True)


def _pipeline_collision(conn, tenant_id: str) -> None:
    set_tenant(conn, tenant_id)
    contact = ContactRepository(conn).insert("Alex Morgan", "7025550142", "alex.morgan@example.com", "ext-alex")
    LeadRepository(conn).insert(contact["id"], "web", "drain", "Slow drain", "89101", "lead-alex", Decimal("180.00"))


def _technician(conn, name: str, skills: list[str], user_id: str | None) -> str:
    row = conn.execute(
        """
        INSERT INTO technicians (tenant_id, full_name, skills, user_id)
        VALUES (app_tenant(), %s, %s, %s)
        RETURNING id
        """,
        (name, skills, user_id),
    ).fetchone()
    return str(row["id"])


def _appointment(conn, contact_id: str, technician_id: str, title: str, status: str, start_hours: int) -> str:
    row = conn.execute(
        """
        INSERT INTO appointments (tenant_id, contact_id, technician_id, starts_at, ends_at, status, title)
        VALUES (
          app_tenant(), %s, %s,
          now() + make_interval(hours => %s), now() + make_interval(hours => %s),
          %s, %s
        )
        RETURNING id
        """,
        (contact_id, technician_id, start_hours, start_hours + 2, status, title),
    ).fetchone()
    return str(row["id"])


def _job(conn, contact_id: str, technician_id: str, title: str, status: str, appointment_id: str | None) -> None:
    conn.execute(
        """
        INSERT INTO jobs (tenant_id, contact_id, technician_id, appointment_id, title, status, priority)
        VALUES (app_tenant(), %s, %s, %s, %s, %s, 'standard')
        """,
        (contact_id, technician_id, appointment_id, title, status),
    )


def _meeting(conn) -> None:
    conn.execute(
        """
        INSERT INTO team_meetings (tenant_id, title, notes, location, starts_at, ends_at)
        VALUES (
          app_tenant(),
          'Morning dispatch huddle',
          'Walk the board before the first visit.',
          'Shop office',
          (date_trunc('day', now() AT TIME ZONE 'America/Los_Angeles') + interval '1 day' + time '08:00')
            AT TIME ZONE 'America/Los_Angeles',
          (date_trunc('day', now() AT TIME ZONE 'America/Los_Angeles') + interval '1 day' + time '08:30')
            AT TIME ZONE 'America/Los_Angeles'
        )
        """
    )


def _goal(conn) -> None:
    today = date.today()
    quarter = (today.month - 1) // 3 + 1
    conn.execute(
        """
        INSERT INTO quarterly_goals (tenant_id, title, detail, goal_year, quarter, status, progress)
        VALUES (app_tenant(), %s, %s, %s, %s, 'on_track', 40)
        """,
        ("Cut callback rate", "Fewer return visits after an AC diagnostic.", today.year, quarter),
    )


def _quote(conn, contact_id: str, title: str, total: Decimal, status: str, review: bool) -> None:
    conn.execute(
        """
        INSERT INTO quotes (tenant_id, contact_id, title, status, total_amount, margin_bps, needs_review)
        VALUES (app_tenant(), %s, %s, %s, %s, 4100, %s)
        """,
        (contact_id, title, status, total, review),
    )


def _invoice(conn, contact_id: str, total: Decimal, balance: Decimal, status: str) -> None:
    conn.execute(
        """
        INSERT INTO invoices (tenant_id, contact_id, status, total_amount, balance_amount, due_on)
        VALUES (app_tenant(), %s, %s, %s, %s, CURRENT_DATE + 14)
        """,
        (contact_id, status, total, balance),
    )


def _review(conn, contact_id: str, rating: int, status: str) -> None:
    conn.execute(
        """
        INSERT INTO reviews (tenant_id, contact_id, private_rating, status, public_url)
        VALUES (app_tenant(), %s, %s, %s, %s)
        """,
        (contact_id, rating, status, "https://example.com/review" if rating >= 4 else None),
    )


def _consent(conn, phone: str, granted: bool) -> None:
    conn.execute(
        """
        INSERT INTO consent_records (tenant_id, phone, channel, granted)
        VALUES (app_tenant(), %s, 'sms', %s)
        """,
        (phone, granted),
    )


def _metrics_and_activity(conn, tenant_id: str) -> None:
    set_tenant(conn, tenant_id)
    rows = [
        ("intake", "Intake", "Marketing", "healthy", 128, 96, 4, 420, 0, 0, 40, 3),
        ("qualification", "Qualification", "Sales", "healthy", 96, 94, 6, 180, 0, 0, 30, 1),
        ("scheduling", "Scheduling", "Operations", "healthy", 74, 97, 3, 260, 0, 0, 22, 2),
        ("quoting", "Quoting", "Sales", "attention", 41, 88, 12, 510, 0, 0, 18, 6),
        ("follow_up", "Follow-up", "Customer Service", "healthy", 210, 99, 1, 140, 0, 0, 55, 0),
        ("payments", "Payments", "Finance", "healthy", 33, 91, 9, 390, 0, 0, 8, 4),
        ("reviews", "Reviews", "Customer Service", "healthy", 19, 100, 0, 200, 0, 0, 6, 1),
        ("escalation", "Escalation", "Operations", "attention", 11, 100, 0, 90, 0, 0, 11, 11),
        ("manager_summary", "Manager summary", "Finance", "idle", 7, 100, 0, 800, 0, 0, 2, 0),
        ("voice", "Voice receptionist", "Customer Service", "healthy", 54, 93, 7, 700, 0, 0, 20, 5),
    ]
    for row in rows:
        conn.execute(
            """
            INSERT INTO agent_metrics (
              tenant_id, agent_key, display_name, sector, status, tasks_run, success_rate, error_rate,
              latency_ms, cost_amount, tokens, handoffs, escalations, last_activity
            )
            VALUES (app_tenant(), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now() - interval '8 minutes')
            """,
            row,
        )
        conn.execute(
            """
            INSERT INTO metric_samples (tenant_id, agent_key, latency_ms, cost_amount, tokens, success)
            VALUES (app_tenant(), %s, %s, 0, 0, true)
            """,
            (row[0], row[7]),
        )
    notes = [
        ("Marketing", "engineer", "Casey Nguyen", "Simulated a web lead through the inbox", "ok"),
        ("Marketing", "agent", "Intake", "Stored a new lead and queued the first reply", "ok"),
        ("Sales", "agent", "Quoting", "Held a quote for owner review. Total came from the catalog", "attention"),
        ("Sales", "engineer", "Jordan Hale", "Updated the approval threshold in settings", "ok"),
        ("Operations", "agent", "Scheduling", "Held a slot for Riley Brooks", "ok"),
        ("Operations", "agent", "Escalation", "Opened a priority 1 task for a safety keyword", "attention"),
        ("Finance", "agent", "Payments", "Recorded a mock deposit. Vendor spend is zero", "ok"),
        ("Customer Service", "agent", "Follow-up", "Deferred an SMS that landed inside quiet hours", "ok"),
        ("Customer Service", "engineer", "Riley Brooks", "Marked a job en route", "ok"),
    ]
    for note in notes:
        conn.execute(
            """
            INSERT INTO agent_activity (tenant_id, sector, actor_kind, actor_name, summary, status)
            VALUES (app_tenant(), %s, %s, %s, %s, %s)
            """,
            note,
        )


if __name__ == "__main__":
    # Demo companies and fictional people only when asked. A real deployment runs bootstrap and gets none.
    if os.environ.get("SEED_DEMO_DATA", "").strip() == "1":
        seed(os.environ["DATABASE_URL_MIGRATE"], os.environ.get("DEMO_PASSWORD", "summit-peak-demo"))
    else:
        from northcrest_db.bootstrap import main as bootstrap_main

        bootstrap_main()
