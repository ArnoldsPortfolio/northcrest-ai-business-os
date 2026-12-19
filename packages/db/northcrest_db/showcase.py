# ruff: noqa: E501 (the rows below are data tables)
"""Showcase data so a fresh desk looks lived in. Fictional people and companies only.

Runs once per company (a marker event stops a second run) and never touches a company that
already has its own contacts, so real data is safe.
"""

from decimal import Decimal

import psycopg

from northcrest_db.repositories import ContactRepository, EventRepository, LeadRepository
from northcrest_db.session import set_tenant

_MARKER = "tenant.showcase_seeded"

# name, phone, email, source, problem, zip, budget, stage, quote title, quote total, lost reason
_LEADS = [
    ("Avery Collins", "7025550201", "avery.collins@example.com", "web", "AC blowing warm air", "89101", "350.00", "new", None, None, ""),
    ("Morgan Reyes", "7025550202", "morgan.reyes@example.com", "call", "Water heater leaking", "89102", "900.00", "new", None, None, ""),
    ("Taylor Brennan", "7025550203", "taylor.brennan@example.com", "web", "Annual furnace tune-up", "89109", "180.00", "contacted", None, None, ""),
    ("Sam Okafor", "7025550204", "sam.okafor@example.com", "call", "Drain keeps clogging", "89117", "240.00", "contacted", None, None, ""),
    (
        "Dana Whitfield",
        "7025550205",
        "dana.whitfield@example.com",
        "web",
        "Duct repair in the attic",
        "89101",
        "1850.00",
        "quoted",
        "Duct repair",
        "1850.00",
        "",
    ),
    (
        "Priya Shah",
        "7025550206",
        "priya.shah@example.com",
        "call",
        "Thermostat replacement",
        "89109",
        "620.00",
        "quoted",
        "Smart thermostat install",
        "620.00",
        "",
    ),
    ("Lee Navarro", "7025550207", "lee.navarro@example.com", "web", "Full system replacement", "89102", "7200.00", "won", "System replacement", "6800.00", ""),
    ("Jamie Ortiz", "7025550208", "jamie.ortiz@example.com", "web", "Mini-split install", "89117", "3400.00", "won", "Mini-split install", "3400.00", ""),
    (
        "Chris Delgado",
        "7025550209",
        "chris.delgado@example.com",
        "call",
        "Rooftop unit quote",
        "89101",
        "2200.00",
        "lost",
        "Rooftop unit",
        "2200.00",
        "Went with a cheaper bid",
    ),
    ("Alex Winters", "7025550210", "alex.winters@example.com", "simulator", "Strange noise from a vent", "89109", "150.00", "new", None, None, ""),
]

# lead index, job title, job status, appointment offset in hours (None = no visit)
_JOBS = [
    (0, "AC not cooling, Collins residence", "scheduled", 3),
    (1, "Water heater swap, Reyes", "scheduled", 27),
    (2, "Furnace tune-up, Brennan", "quoted", None),
    (4, "Duct repair, Whitfield", "quoted", None),
    (5, "Thermostat swap, Shah", "en_route", 1),
    (3, "Leak under the sink, Okafor", "arrived", 0),
    (7, "Mini-split install, Ortiz", "in_progress", -2),
    (6, "Full system replacement, Navarro", "completed", -30),
    (6, "Maintenance plan, Navarro", "paid", -50),
    (8, "Rooftop unit, Delgado", "lost", None),
]

# agent key, display name, sector, status, tasks, success %, error %, latency ms, tokens, handoffs, escalations
_AGENTS = [
    ("intake", "Intake", "Marketing", "healthy", 1280, 96, 4, 420, 40, 3),
    ("qualification", "Qualification", "Sales", "healthy", 960, 94, 6, 180, 30, 1),
    ("scheduling", "Scheduling", "Operations", "healthy", 740, 97, 3, 260, 22, 2),
    ("quoting", "Quoting", "Sales", "attention", 410, 88, 12, 510, 18, 6),
    ("follow_up", "Follow-up", "Customer Service", "healthy", 2100, 99, 1, 140, 55, 0),
    ("payments", "Payments", "Finance", "healthy", 330, 91, 9, 390, 8, 4),
    ("reviews", "Reviews", "Customer Service", "healthy", 190, 100, 0, 200, 6, 1),
    ("escalation", "Escalation", "Operations", "attention", 110, 100, 0, 90, 11, 11),
    ("manager_summary", "Manager summary", "Finance", "idle", 70, 100, 0, 800, 2, 0),
    ("voice", "Voice receptionist", "Customer Service", "healthy", 540, 93, 7, 700, 20, 5),
]

# sector, actor kind, actor name, summary, status
_ACTIVITY = [
    ("Marketing", "agent", "Intake", "Stored a new lead and queued the first reply", "ok"),
    ("Marketing", "engineer", "Casey Nguyen", "Simulated a web lead through the inbox", "ok"),
    ("Sales", "agent", "Quoting", "Held a quote for owner review. Total came from the catalog", "attention"),
    ("Sales", "agent", "Qualification", "Scored a lead as tier A", "ok"),
    ("Sales", "engineer", "Jordan Hale", "Updated the approval threshold in settings", "ok"),
    ("Operations", "agent", "Scheduling", "Held a slot for the next open technician", "ok"),
    ("Operations", "agent", "Escalation", "Opened a priority 1 task for a safety keyword", "attention"),
    ("Finance", "agent", "Payments", "Recorded a mock deposit. Vendor spend is zero", "ok"),
    ("Customer Service", "agent", "Follow-up", "Deferred an SMS that landed inside quiet hours", "ok"),
    ("Customer Service", "agent", "Voice receptionist", "Took a message about a leaking water heater", "ok"),
    ("Customer Service", "engineer", "Riley Brooks", "Marked a job en route", "ok"),
]


def seed_showcase(conn: psycopg.Connection, tenant_id: str) -> bool:
    """Returns True when it added data."""
    set_tenant(conn, tenant_id)
    done = conn.execute("SELECT 1 FROM events WHERE tenant_id = app_tenant() AND name = %s LIMIT 1", (_MARKER,)).fetchone()
    has_contacts = conn.execute("SELECT 1 FROM contacts WHERE tenant_id = app_tenant() AND deleted_at IS NULL LIMIT 1").fetchone()
    if done or has_contacts:
        return False
    leads = _contacts_and_leads(conn)
    _jobs(conn, leads)
    _money(conn, leads)
    _agents(conn)
    EventRepository(conn).insert(_MARKER, {})
    return True


def _contacts_and_leads(conn: psycopg.Connection) -> list[dict]:
    contacts = ContactRepository(conn)
    leads = LeadRepository(conn)
    found: list[dict] = []
    for index, row in enumerate(_LEADS):
        name, phone, email, source, problem, postal, budget, stage, quote, total, lost = row
        contact = contacts.insert(name, phone, email, f"show-{index}")
        lead = leads.insert(contact["id"], source, "spring-tune-up" if source == "web" else "", problem, postal, f"show-lead-{index}", Decimal(budget))
        conn.execute(
            """
            UPDATE leads
            SET stage = %s, lost_reason = %s,
                contacted_at = CASE WHEN %s <> 'new' THEN now() - interval '2 days' END,
                quoted_at = CASE WHEN %s IN ('quoted', 'won', 'lost') THEN now() - interval '1 day' END,
                closed_at = CASE WHEN %s IN ('won', 'lost') THEN now() END
            WHERE id = %s
            """,
            (stage, lost, stage, stage, stage, lead["id"]),
        )
        found.append({"contact": contact["id"], "lead": lead["id"], "stage": stage, "quote": quote, "total": total})
    return found


def _jobs(conn: psycopg.Connection, leads: list[dict]) -> None:
    tech = [_technician(conn, "Riley Brooks", ["hvac", "electrical"]), _technician(conn, "Quinn Alvarez", ["plumbing"])]
    for position, (index, title, status, offset) in enumerate(_JOBS):
        technician = tech[position % 2]
        appointment = None
        if offset is not None:
            appointment = conn.execute(
                """
                INSERT INTO appointments (tenant_id, contact_id, technician_id, starts_at, ends_at, status, title)
                VALUES (app_tenant(), %s, %s, now() + make_interval(hours => %s), now() + make_interval(hours => %s), 'booked', %s)
                RETURNING id
                """,
                (leads[index]["contact"], technician, offset, offset + 2, title),
            ).fetchone()["id"]
        conn.execute(
            """
            INSERT INTO jobs (tenant_id, contact_id, technician_id, appointment_id, title, status, priority)
            VALUES (app_tenant(), %s, %s, %s, %s, %s, 'standard')
            """,
            (leads[index]["contact"], technician, appointment, title, status),
        )
    conn.execute(
        """
        INSERT INTO team_meetings (tenant_id, title, notes, location, starts_at, ends_at)
        VALUES (app_tenant(), 'Weekly sales review', 'Walk the open quotes.', 'Shop office',
                now() + interval '1 day', now() + interval '1 day 30 minutes')
        """
    )


def _technician(conn: psycopg.Connection, name: str, skills: list[str]) -> str:
    row = conn.execute(
        "INSERT INTO technicians (tenant_id, full_name, skills) VALUES (app_tenant(), %s, %s) RETURNING id",
        (name, skills),
    ).fetchone()
    return str(row["id"])


def _money(conn: psycopg.Connection, leads: list[dict]) -> None:
    for item in leads:
        if not item["quote"]:
            continue
        status = {"quoted": "sent", "won": "accepted", "lost": "declined"}[item["stage"]]
        conn.execute(
            """
            INSERT INTO quotes (tenant_id, contact_id, lead_id, title, status, total_amount, margin_bps, needs_review)
            VALUES (app_tenant(), %s, %s, %s, %s, %s, 4100, false)
            """,
            (item["contact"], item["lead"], item["quote"], status, Decimal(item["total"])),
        )
    invoices = [
        (6, "6800.00", "0.00", "paid"),
        (7, "3400.00", "480.00", "day_7"),
        (4, "240.00", "240.00", "day_7"),
        (2, "129.00", "129.00", "draft"),
    ]
    for index, total, balance, status in invoices:
        conn.execute(
            """
            INSERT INTO invoices (tenant_id, contact_id, status, total_amount, balance_amount, due_on)
            VALUES (app_tenant(), %s, %s, %s, %s, CURRENT_DATE + 14)
            """,
            (leads[index]["contact"], status, Decimal(total), Decimal(balance)),
        )


def _agents(conn: psycopg.Connection) -> None:
    for key, name, sector, status, tasks, success, error, latency, tokens, handoffs in _AGENTS:
        conn.execute(
            """
            INSERT INTO agent_metrics (
              tenant_id, agent_key, display_name, sector, status, tasks_run, success_rate, error_rate,
              latency_ms, cost_amount, tokens, handoffs, escalations, last_activity
            )
            VALUES (app_tenant(), %s, %s, %s, %s, %s, %s, %s, %s, 0, %s, %s, 0, now() - interval '8 minutes')
            ON CONFLICT (tenant_id, agent_key) WHERE deleted_at IS NULL DO NOTHING
            """,
            (key, name, sector, status, tasks, success, error, latency, tokens, handoffs),
        )
    if conn.execute("SELECT 1 FROM agent_activity WHERE tenant_id = app_tenant() LIMIT 1").fetchone():
        return
    # About 90 rows spread over the last 30 hours so the volume chart has a shape.
    for hour in range(90):
        sector, kind, actor, summary, status = _ACTIVITY[hour % len(_ACTIVITY)]
        conn.execute(
            """
            INSERT INTO agent_activity (tenant_id, sector, actor_kind, actor_name, summary, status, created_at)
            VALUES (app_tenant(), %s, %s, %s, %s, %s, now() - make_interval(mins => %s))
            """,
            (sector, kind, actor, summary, status, hour * 20 + hour % 7),
        )
