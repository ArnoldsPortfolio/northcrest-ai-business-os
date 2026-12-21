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
        found = self._existing(fields)
        if found:
            self._fill_blank_details(found, fields)
            return found
        return self._insert(fields)

    def _existing(self, fields: dict) -> str:
        for column in ("email", "phone"):
            matched = self._match(column, fields[column])
            if matched:
                return matched
        return self._named_contact(fields["name"])

    def _match(self, column: str, value: str) -> str:
        if not value:
            return ""
        found = self._conn.execute(
            f"SELECT id FROM contacts WHERE deleted_at IS NULL AND {column} = %(value)s LIMIT 1",  # noqa: S608
            {"value": value},
        ).fetchone()
        return str(found["id"]) if found else ""

    def _insert(self, fields: dict) -> str:
        row = self._conn.execute(
            """
            INSERT INTO contacts (tenant_id, full_name, email, phone)
            VALUES (app_tenant(), %(name)s, %(email)s, %(phone)s)
            RETURNING id
            """,
            {"name": fields["name"], "email": fields["email"] or None, "phone": fields["phone"] or None},
        ).fetchone()
        return str(row["id"])

    def _fill_blank_details(self, contact_id: str, fields: dict) -> None:
        """Keep details already on file. Fill email or phone only when that field is blank."""
        row = self._conn.execute(
            "SELECT email, phone FROM contacts WHERE id = %(id)s AND deleted_at IS NULL",
            {"id": contact_id},
        ).fetchone()
        if not row:
            return
        email = fields["email"] if fields["email"] and not str(row["email"] or "").strip() else None
        phone = fields["phone"] if fields["phone"] and not str(row["phone"] or "").strip() else None
        if not email and not phone:
            return
        self._conn.execute(
            """
            UPDATE contacts
            SET email = COALESCE(%(email)s, email),
                phone = COALESCE(%(phone)s, phone)
            WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {"email": email, "phone": phone, "id": contact_id},
        )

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
