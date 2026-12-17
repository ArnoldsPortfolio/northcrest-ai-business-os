"""Import batches for the session tenant. Queries use app_tenant()."""

from psycopg import Connection
from psycopg.errors import ExclusionViolation, UniqueViolation


class ImportStore:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def timezone_name(self) -> str:
        row = self._conn.execute("SELECT timezone FROM tenants WHERE id = app_tenant()").fetchone()
        return str(row["timezone"]) if row and row["timezone"] else "America/Los_Angeles"

    def contacts(self) -> list[dict]:
        from northcrest_core.consent import address_key

        rows = []
        for row in self._conn.execute(
            "SELECT id, phone, email FROM contacts WHERE deleted_at IS NULL"
        ).fetchall():
            item = dict(row)
            item["phone_key"] = address_key("sms", item.get("phone") or "")
            item["email_key"] = address_key("email", item.get("email") or "")
            rows.append(item)
        return rows

    def technicians(self, name: str) -> list[str]:
        found = self._conn.execute(
            """
            SELECT id FROM technicians
            WHERE deleted_at IS NULL AND btrim(full_name) = %(name)s
            """,
            {"name": name.strip()},
        ).fetchall()
        return [str(row["id"]) for row in found]

    def overlapping(self, technician_id: str, starts, ends) -> str:
        row = self._conn.execute(
            """
            SELECT id FROM appointments
            WHERE deleted_at IS NULL
              AND technician_id = %(tech)s
              AND status IN ('held', 'booked', 'in_progress')
              AND starts_at < %(ends)s AND ends_at > %(starts)s
            LIMIT 1
            """,
            {"tech": technician_id, "starts": starts, "ends": ends},
        ).fetchone()
        return str(row["id"]) if row else ""

    def insert_contact(self, name: str, phone: str, email: str, external_id: str, batch_id: str | None = None) -> str:
        row = self._conn.execute(
            """
            INSERT INTO contacts (tenant_id, full_name, phone, email, external_id, import_batch_id)
            VALUES (app_tenant(), %(name)s, %(phone)s, %(email)s, %(external)s, %(batch)s)
            RETURNING id
            """,
            {"name": name, "phone": phone, "email": email, "external": external_id, "batch": batch_id},
        ).fetchone()
        return str(row["id"])

    def insert_lead(self, contact_id: str, fields: dict, external_id: str, batch_id: str | None = None) -> str | None:
        try:
            with self._conn.transaction():
                row = self._conn.execute(
                    """
                    INSERT INTO leads (
                      tenant_id, contact_id, source, campaign, status, stage, problem,
                      postal_code, external_id, budget_amount, lost_reason, urgency, import_batch_id
                    )
                    VALUES (
                      app_tenant(), %(contact)s, %(source)s, %(campaign)s, 'open', %(stage)s,
                      %(problem)s, %(postal)s, %(external)s, %(budget)s, %(reason)s, 'routine', %(batch)s
                    )
                    RETURNING id
                    """,
                    {
                        "contact": contact_id,
                        "source": fields.get("source") or "import",
                        "campaign": fields.get("campaign") or "",
                        "stage": (fields.get("stage") or "new").strip().lower(),
                        "problem": fields.get("problem") or "",
                        "postal": fields.get("postal_code") or "",
                        "external": external_id,
                        "budget": _blank_money(fields.get("budget_amount")),
                        "reason": fields.get("lost_reason") or "",
                        "batch": batch_id,
                    },
                ).fetchone()
        except UniqueViolation:
            return None
        return str(row["id"])

    def insert_won_quote(self, contact_id: str, lead_id: str, total: str) -> None:
        self._conn.execute(
            """
            INSERT INTO quotes (tenant_id, contact_id, lead_id, title, status, total_amount, needs_review)
            VALUES (app_tenant(), %(contact)s, %(lead)s, 'Imported', 'accepted', %(total)s, false)
            """,
            {"contact": contact_id, "lead": lead_id, "total": total},
        )

    def insert_visit(self, contact_id: str | None, technician_id: str, starts, ends, title: str, status: str, batch_id: str | None = None) -> str | None:
        try:
            with self._conn.transaction():
                row = self._conn.execute(
                    """
                    INSERT INTO appointments (
                      tenant_id, contact_id, technician_id, starts_at, ends_at, status, title, import_batch_id
                    )
                    VALUES (app_tenant(), %(contact)s, %(tech)s, %(starts)s, %(ends)s, %(status)s, %(title)s, %(batch)s)
                    RETURNING id
                    """,
                    {
                        "contact": contact_id,
                        "tech": technician_id,
                        "starts": starts,
                        "ends": ends,
                        "status": status,
                        "title": title or "Imported visit",
                        "batch": batch_id,
                    },
                ).fetchone()
        except ExclusionViolation:
            return None
        return str(row["id"])

    def committed(self, content_sha: str, mapping_sha: str, target: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT id, row_count FROM import_batches
            WHERE content_sha256 = %(content)s AND mapping_sha256 = %(mapping)s
              AND target = %(target)s AND status = 'committed' AND deleted_at IS NULL
            """,
            {"content": content_sha, "mapping": mapping_sha, "target": target},
        ).fetchone()
        return dict(row) if row else None

    def insert_batch(self, actor: str, target: str, status: str, content_sha: str, mapping_sha: str, size: int, count: int) -> str:
        row = self._conn.execute(
            """
            INSERT INTO import_batches (
              tenant_id, actor_user_id, target, status, content_sha256, mapping_sha256, byte_size, row_count
            )
            VALUES (app_tenant(), %(actor)s, %(target)s, %(status)s, %(content)s, %(mapping)s, %(size)s, %(count)s)
            RETURNING id
            """,
            {
                "actor": actor,
                "target": target,
                "status": status,
                "content": content_sha,
                "mapping": mapping_sha,
                "size": size,
                "count": count,
            },
        ).fetchone()
        return str(row["id"])

    def insert_row(self, batch_id: str, number: int, outcome: str, message: str, claim: str, external_id: str, payload: dict) -> None:
        import json

        self._conn.execute(
            """
            INSERT INTO import_rows (
              tenant_id, batch_id, row_number, consent, outcome, message, file_claim, external_id, payload
            )
            VALUES (
              app_tenant(), %(batch)s, %(number)s, 'unknown', %(outcome)s, %(message)s, %(claim)s, %(external)s, %(payload)s::jsonb
            )
            """,
            {
                "batch": batch_id,
                "number": number,
                "outcome": outcome,
                "message": message,
                "claim": claim,
                "external": external_id,
                "payload": json.dumps(payload),
            },
        )

    def batch(self, batch_id: str) -> dict | None:
        row = self._conn.execute(
            """
            SELECT id, target, status, content_sha256, mapping_sha256
            FROM import_batches
            WHERE id = %(id)s AND deleted_at IS NULL
            """,
            {"id": batch_id},
        ).fetchone()
        return dict(row) if row else None

    def rows_for(self, batch_id: str) -> list[dict]:
        return [
            dict(row)
            for row in self._conn.execute(
                """
                SELECT row_number, outcome, message, file_claim, external_id, payload
                FROM import_rows
                WHERE batch_id = %(id)s AND deleted_at IS NULL
                ORDER BY row_number
                """,
                {"id": batch_id},
            ).fetchall()
        ]

    def mark_committed(self, batch_id: str) -> None:
        self._conn.execute(
            "UPDATE import_batches SET status = 'committed', updated_at = now() WHERE id = %(id)s",
            {"id": batch_id},
        )

    def history(self) -> list[dict]:
        return [
            dict(row)
            for row in self._conn.execute(
                """
                SELECT b.id, b.target, b.status, b.row_count, b.updated_at,
                  (SELECT count(*) FROM leads l WHERE l.import_batch_id = b.id AND l.deleted_at IS NULL) AS leads,
                  (SELECT count(*) FROM appointments a WHERE a.import_batch_id = b.id AND a.deleted_at IS NULL) AS visits
                FROM import_batches b
                WHERE b.status IN ('committed', 'undone') AND b.deleted_at IS NULL
                ORDER BY b.updated_at DESC LIMIT 10
                """
            ).fetchall()
        ]

    def batch_times(self, batch_id: str) -> dict | None:
        row = self._conn.execute("SELECT status, updated_at FROM import_batches WHERE id = %(id)s AND deleted_at IS NULL", {"id": batch_id}).fetchone()
        return dict(row) if row else None

    def undo_batch(self, batch_id: str) -> dict:
        """Soft-delete what one import created. A person stays if anything live still points at them."""
        params = {"id": batch_id}
        gone = self._conn.execute("UPDATE leads SET deleted_at = now() WHERE import_batch_id = %(id)s AND deleted_at IS NULL RETURNING id", params)
        leads = [str(row["id"]) for row in gone.fetchall()]
        self._conn.execute(
            "UPDATE quotes SET deleted_at = now() WHERE lead_id = ANY(%(leads)s::uuid[]) AND title = 'Imported' AND deleted_at IS NULL",
            {"leads": leads},
        )
        visits = self._conn.execute("UPDATE appointments SET deleted_at = now() WHERE import_batch_id = %(id)s AND deleted_at IS NULL", params).rowcount
        people = self._conn.execute(
            """
            UPDATE contacts c SET deleted_at = now()
            WHERE c.import_batch_id = %(id)s AND c.deleted_at IS NULL
              AND NOT EXISTS (SELECT 1 FROM leads l WHERE l.contact_id = c.id AND l.deleted_at IS NULL)
              AND NOT EXISTS (SELECT 1 FROM appointments a WHERE a.contact_id = c.id AND a.deleted_at IS NULL)
              AND NOT EXISTS (SELECT 1 FROM quotes q WHERE q.contact_id = c.id AND q.deleted_at IS NULL)
            """,
            params,
        ).rowcount
        self._conn.execute("UPDATE import_batches SET status = 'undone', updated_at = now() WHERE id = %(id)s", params)
        return {"leads": len(leads), "visits": visits, "people": people}

    def audit(self, actor: str, action: str, batch_id: str) -> None:
        self._conn.execute(
            """
            INSERT INTO audit_log (tenant_id, actor, action, subject_id)
            VALUES (app_tenant(), %(actor)s, %(action)s, %(subject)s)
            """,
            {"actor": actor, "action": action, "subject": batch_id},
        )


def _blank_money(value: str | None):
    if not value:
        return None
    return value.replace("$", "").replace(",", "").strip()
