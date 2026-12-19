"""Saves one lead from chat: the person as a contact, then the lead on the sales board."""

from psycopg import Connection


class PostgresLeadWriter:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def create(self, fields: dict) -> dict:
        with self._conn.transaction():
            contact_id = self._contact(fields)
            row = self._conn.execute(
                """
                INSERT INTO leads (tenant_id, contact_id, source, status, stage, problem, postal_code, budget_amount, urgency)
                VALUES (app_tenant(), %(contact)s, %(source)s, 'open', 'new', %(problem)s, %(postal)s, %(budget)s, 'routine')
                RETURNING id
                """,
                {
                    "contact": contact_id,
                    "source": fields["source"],
                    "problem": fields["problem"],
                    "postal": fields["postal_code"],
                    "budget": fields["budget"],
                },
            ).fetchone()
        return {"lead_id": str(row["id"]), "contact_id": contact_id, "name": fields["name"]}

    def _contact(self, fields: dict) -> str:
        """A person already on file with the same email, phone, or name is reused, not copied."""
        for column in ("email", "phone"):
            if not fields[column]:
                continue
            found = self._conn.execute(
                f"SELECT id FROM contacts WHERE deleted_at IS NULL AND {column} = %(value)s LIMIT 1",  # noqa: S608
                {"value": fields[column]},
            ).fetchone()
            if found:
                return str(found["id"])
        named = self._named_contact(fields["name"])
        if named:
            return named
        row = self._conn.execute(
            """
            INSERT INTO contacts (tenant_id, full_name, email, phone)
            VALUES (app_tenant(), %(name)s, %(email)s, %(phone)s)
            RETURNING id
            """,
            {"name": fields["name"], "email": fields["email"] or None, "phone": fields["phone"] or None},
        ).fetchone()
        return str(row["id"])

    def _named_contact(self, name: str) -> str:
        """Reuse a live contact with this name. Prefer one that already has email or phone, then the earliest created."""
        row = self._conn.execute(
            """
            SELECT id FROM contacts
            WHERE deleted_at IS NULL AND lower(btrim(full_name)) = lower(btrim(%(name)s))
            ORDER BY
              CASE
                WHEN nullif(btrim(coalesce(email, '')), '') IS NOT NULL
                  OR nullif(btrim(coalesce(phone, '')), '') IS NOT NULL
                THEN 0
                ELSE 1
              END,
              created_at ASC,
              id ASC
            LIMIT 1
            """,
            {"name": name},
        ).fetchone()
        if not row:
            return ""
        return str(row["id"])
