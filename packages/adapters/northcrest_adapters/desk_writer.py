"""Saves what the owner asks for in chat into the same tables the app screens read."""

from decimal import Decimal

from northcrest_db.dispatch_store import DispatchCalendarStore
from psycopg import Connection

from northcrest_adapters.insights_read import PostgresInsights


class PostgresDeskWriter:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn
        self._calendar = DispatchCalendarStore(conn)

    def zone(self) -> str:
        return str(self._calendar.tenant_view()["timezone"])

    def add_contact(self, fields: dict) -> dict:
        with self._conn.transaction():
            contact_id = self._contact(fields["name"], fields["email"], fields["phone"])
            company = None
            if fields["company"]:
                company = self._company({"name": fields["company"]}, contact_id)
        seen = "Sales > Companies" if company else "saved as a contact"
        return {"contact_id": contact_id, "name": fields["name"], "company": fields["company"], "company_id": company, "seen_in": seen}

    def add_company(self, fields: dict) -> dict:
        with self._conn.transaction():
            contact_id = None
            if fields["contact_name"] or fields["email"] or fields["phone"]:
                contact_id = self._contact(fields["contact_name"] or "Main contact", fields["email"], fields["phone"])
            company_id = self._company(fields, contact_id)
        return {"company_id": company_id, "name": fields["name"], "seen_in": "Sales > Companies"}

    def create_task(self, fields: dict, user_id: str) -> dict:
        row = self._conn.execute(
            "INSERT INTO tasks (tenant_id, title, due_at, created_by) VALUES (app_tenant(), %(title)s, %(due)s, %(by)s) RETURNING id",
            {"title": fields["title"], "due": fields["due_at"], "by": user_id},
        ).fetchone()
        return {"task_id": str(row["id"]), "title": fields["title"], "due": fields["due_at"], "seen_in": "Calendar > Tasks"}

    def create_quote(self, fields: dict) -> dict:
        with self._conn.transaction():
            customer = fields["customer"]
            contact_id = self._contact(customer["name"], customer["email"], customer["phone"])
            lead = self._conn.execute(
                "SELECT id FROM leads WHERE contact_id = %(c)s AND deleted_at IS NULL ORDER BY created_at DESC LIMIT 1", {"c": contact_id}
            ).fetchone()
            quote = self._conn.execute(
                """
                INSERT INTO quotes (tenant_id, contact_id, lead_id, title, status, total_amount, needs_review)
                VALUES (app_tenant(), %(contact)s, %(lead)s, %(title)s, 'draft', %(total)s, false)
                RETURNING id
                """,
                {"contact": contact_id, "lead": lead["id"] if lead else None, "title": fields["title"], "total": fields["total"]},
            ).fetchone()
            for line in fields["lines"]:
                self._conn.execute(
                    """
                    INSERT INTO quote_lines (tenant_id, quote_id, sku, qty, unit_price, unit_cost)
                    VALUES (app_tenant(), %(quote)s, %(sku)s, %(qty)s, %(price)s, 0)
                    """,
                    {"quote": quote["id"], "sku": line["sku"], "qty": line["qty"], "price": line["unit_price"]},
                )
        return {"quote_id": str(quote["id"]), "title": fields["title"], "total": fields["total"], "status": "draft", "not_sent": True, "seen_in": "Sales"}

    def create_invoice(self, fields: dict) -> dict:
        with self._conn.transaction():
            customer = fields["customer"]
            contact_id = self._contact(customer["name"], customer["email"], customer["phone"])
            row = self._conn.execute(
                """
                INSERT INTO invoices (tenant_id, contact_id, status, total_amount, balance_amount, due_on)
                VALUES (app_tenant(), %(contact)s, 'draft', %(total)s, %(total)s, COALESCE(%(due)s, CURRENT_DATE + 14))
                RETURNING id, due_on
                """,
                {"contact": contact_id, "total": fields["total"], "due": fields["due_on"]},
            ).fetchone()
        return {"invoice_id": str(row["id"]), "total": fields["total"], "due_on": row["due_on"], "status": "draft", "not_sent": True, "seen_in": "Invoices"}

    def add_vendor(self, fields: dict) -> dict:
        saved = PostgresInsights(self._conn).add_vendor(fields)
        return {"vendor_id": str(saved["id"]), "name": saved["name"], "seen_in": "Vendors"}

    def add_goal(self, fields: dict, user_id: str) -> dict:
        saved = self._calendar.insert_goal(fields, user_id)
        where = "Calendar > Quarterly goals"
        return {"goal_id": str(saved["id"]), "title": saved["title"], "year": saved["year"], "quarter": saved["quarter"], "seen_in": where}

    def _contact(self, name: str, email: str, phone: str) -> str:
        """A person already on file with the same email, phone or name is reused, not copied."""
        for column, value in (("email", email), ("phone", phone), ("lower(full_name)", name.lower())):
            if not value:
                continue
            found = self._conn.execute(
                f"SELECT id FROM contacts WHERE deleted_at IS NULL AND {column} = %(v)s LIMIT 1",  # noqa: S608
                {"v": value},
            ).fetchone()
            if found:
                return str(found["id"])
        row = self._conn.execute(
            "INSERT INTO contacts (tenant_id, full_name, email, phone) VALUES (app_tenant(), %(n)s, %(e)s, %(p)s) RETURNING id",
            {"n": name, "e": email or None, "p": phone or None},
        ).fetchone()
        return str(row["id"])

    def _company(self, fields: dict, contact_id: str | None) -> str:
        """One company per name. A second mention fills in details it was missing and keeps what is there."""
        found = self._conn.execute(
            "SELECT id, primary_contact_id FROM companies WHERE deleted_at IS NULL AND lower(name) = %(n)s", {"n": fields["name"].lower()}
        ).fetchone()
        patch = {k: fields.get(k) for k in ("industry", "city", "stage", "notes") if fields.get(k)}
        deal: Decimal | None = fields.get("deal_value")
        if found:
            sets = [f"{k} = %({k})s" for k in patch] + (["deal_value = %(deal)s"] if deal is not None else [])
            if contact_id and not found["primary_contact_id"]:
                sets.append("primary_contact_id = %(contact)s")
            if sets:
                values = {**patch, "deal": deal, "contact": contact_id, "id": found["id"]}
                self._conn.execute(f"UPDATE companies SET {', '.join(sets)} WHERE id = %(id)s", values)  # noqa: S608
            return str(found["id"])
        row = self._conn.execute(
            """
            INSERT INTO companies (tenant_id, name, industry, city, stage, deal_value, primary_contact_id, notes)
            VALUES (app_tenant(), %(name)s, %(industry)s, %(city)s, %(stage)s, %(deal)s, %(contact)s, %(notes)s)
            RETURNING id
            """,
            {
                "name": fields["name"],
                "industry": patch.get("industry", ""),
                "city": patch.get("city", ""),
                "stage": patch.get("stage", "New"),
                "deal": deal,
                "contact": contact_id,
                "notes": patch.get("notes", ""),
            },
        ).fetchone()
        return str(row["id"])
