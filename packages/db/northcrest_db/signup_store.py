"""Create a company and its owner from a self-signup. The app role calls one database function."""

import psycopg
from psycopg.rows import dict_row

from northcrest_db.bootstrap import _REAL_CONFIG, slugify
from northcrest_db.seed import _MODULE_KEYS, _ensure_one_spec
from northcrest_db.session import tenant_connection


class EmailTaken(Exception):
    """A live account already uses this email."""


class CompanySignupStore:
    def __init__(self, app_dsn: str) -> None:
        self._app_dsn = app_dsn

    def provision(self, email: str, password_hash: str, full_name: str, company_name: str) -> dict:
        slug = slugify(company_name) or "company"
        row = self._insert(email, password_hash, full_name, company_name, slug)
        self._seed_workflows(str(row["tenant_id"]))
        return {
            "user_id": str(row["user_id"]),
            "tenant_id": str(row["tenant_id"]),
            "role": str(row["role"]),
            "full_name": str(row["full_name"]),
            "session_version": int(row["session_version"] or 1),
            "email": email,
            "company_name": company_name,
        }

    def _insert(self, email: str, password_hash: str, full_name: str, company_name: str, slug: str) -> dict:
        try:
            with psycopg.connect(self._app_dsn, row_factory=dict_row) as conn:
                row = conn.execute(
                    "SELECT * FROM app_self_signup(%s, %s, %s, %s, %s::jsonb, %s, %s)",
                    (email, password_hash, full_name, company_name, psycopg.types.json.Jsonb(_REAL_CONFIG), list(_MODULE_KEYS), slug),
                ).fetchone()
                conn.commit()
        except psycopg.errors.RaiseException as exc:
            if "email_taken" in str(exc):
                raise EmailTaken from None
            raise
        if row is None:
            raise RuntimeError("signup did not return a company")
        return row

    def _seed_workflows(self, tenant_id: str) -> None:
        from northcrest_workflows.spec import code_keys, load_seeded_spec

        with tenant_connection(self._app_dsn, tenant_id) as conn:
            for key in code_keys():
                spec, digest = load_seeded_spec(key)
                _ensure_one_spec(conn, tenant_id, spec.key, spec.name, digest, spec.model_dump(mode="json"))
