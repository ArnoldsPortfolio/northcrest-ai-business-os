"""Sign-up applications. Submitting uses the app role through a database function; reviewing uses the platform role."""

import psycopg
from psycopg.rows import dict_row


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
