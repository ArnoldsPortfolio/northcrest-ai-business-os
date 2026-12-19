"""Sign-up applications. Submitting uses the app role through a database function; reviewing uses the platform role."""

import secrets

import psycopg
from psycopg.rows import dict_row

from northcrest_db.bootstrap import _REAL_CONFIG, slugify
from northcrest_db.passwords import hash_password
from northcrest_db.seed import _MODULE_KEYS, _ensure_one_spec
from northcrest_db.session import tenant_connection


class TooManyApplications(Exception):
    pass


def submit(app_dsn: str, fields: dict) -> str:
    try:
        with psycopg.connect(app_dsn, row_factory=dict_row) as conn:
            row = conn.execute(
                "SELECT app_submit_application(%(company_name)s, %(contact_name)s, %(email)s, %(phone)s, %(industry)s, "
                "%(team_size)s, %(timezone)s, %(current_tools)s, %(wants)s) AS id",
                fields,
            ).fetchone()
            conn.commit()
    except psycopg.errors.RaiseException as exc:
        if "too_many_applications" in str(exc):
            raise TooManyApplications from None
        raise
    return str(row["id"])


def listing(platform_dsn: str, status: str | None = None) -> list[dict]:
    with psycopg.connect(platform_dsn, row_factory=dict_row) as conn:
        if status:
            rows = conn.execute("SELECT * FROM signup_applications WHERE status = %s ORDER BY created_at DESC LIMIT 200", (status,))
        else:
            rows = conn.execute("SELECT * FROM signup_applications ORDER BY created_at DESC LIMIT 200")
        return rows.fetchall()


def review(platform_dsn: str, application_id: str, status: str, notes: str) -> dict | None:
    with psycopg.connect(platform_dsn, row_factory=dict_row) as conn:
        row = conn.execute(
            "UPDATE signup_applications SET status = %s, notes = %s, updated_at = now() WHERE id = %s::uuid RETURNING *",
            (status, notes[:2000], application_id),
        ).fetchone()
        conn.commit()
    return row


class CompanyNotCreated(Exception):
    """Plain reason the company could not be made from this application."""


def create_company(platform_dsn: str, app_dsn: str, application_id: str) -> dict:
    """Make the company and its owner from an application. Returns the one-time password, shown to the admin once and never stored."""
    from northcrest_workflows.spec import code_keys, load_seeded_spec

    row = next((item for item in listing(platform_dsn) if str(item["id"]) == application_id), None)
    if row is None:
        raise CompanyNotCreated("Application not found.")
    slug = slugify(row["company_name"]) or "company"
    password = secrets.token_urlsafe(12)
    try:
        with psycopg.connect(platform_dsn, row_factory=dict_row) as conn:
            made = conn.execute(
                "SELECT platform_create_company(%s::uuid, %s::jsonb, %s, %s, %s) AS id",
                (application_id, psycopg.types.json.Jsonb(_REAL_CONFIG), hash_password(password), list(_MODULE_KEYS), slug),
            ).fetchone()
            conn.commit()
    except psycopg.errors.RaiseException as exc:
        if "company_already_created" in str(exc):
            raise CompanyNotCreated("A company was already created from this application.") from None
        raise CompanyNotCreated("Application not found.") from None
    except psycopg.errors.UniqueViolation:
        raise CompanyNotCreated("That email already has an account. Use another email or remove the old account first.") from None
    tenant_id = str(made["id"])
    with tenant_connection(app_dsn, tenant_id) as conn:
        for key in code_keys():
            spec, digest = load_seeded_spec(key)
            _ensure_one_spec(conn, tenant_id, spec.key, spec.name, digest, spec.model_dump(mode="json"))
    return {
        "tenant_id": tenant_id,
        "owner_email": row["email"].lower(),
        "owner_name": row["contact_name"],
        "company_name": row["company_name"],
        "temporary_password": password,
    }
