"""Postgres adapter for estimate_and_pricing: one `PgEstimates` desk.

An estimate is a `quotes` row. Its status, total and contact are real columns; the rest of the estimate (good/better/best options, deposit,
link, selected tier) travels in `quotes.doc`. A new version is a new quote that points at the old one (`supersedes`), and the old one is
kept and marked superseded. The price book is versioned per company in `price_books`; a company with none uses the default book. Refunds and
discount requests are rows in `job_records`.

Gaps, on purpose: there is no customer-facing estimate page yet, so the estimate and deposit links are addresses on the public base URL that
nothing serves; a deposit refund is a record, not money moved; a customer's tax-exempt certificate is not stored; the existing quote screens
do not read `doc` yet.
"""

import copy
import json
import os

from psycopg import Connection

from northcrest_workflows.estimate_and_pricing import pricebook

_SELECT = "SELECT id, contact_id, status, version, supersedes, doc FROM quotes WHERE deleted_at IS NULL"
_OPEN = ("sent", "opened")


def _base() -> str:
    return os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/") or "https://pay.example.com"


class PgEstimates:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    # --- price book, customers, jobs -------------------------------------------------------------------------------------------

    def book(self) -> dict:
        row = self._conn.execute("SELECT data FROM price_books ORDER BY version DESC LIMIT 1").fetchone()
        return dict(row["data"]) if row else copy.deepcopy(pricebook.DEFAULT_BOOK)

    def save_book(self, new: dict, key: str) -> None:
        self._conn.execute(
            "INSERT INTO price_books (tenant_id, version, data) VALUES (app_tenant(), %(v)s, %(d)s::jsonb) ON CONFLICT DO NOTHING",
            {"v": new["version"], "d": json.dumps(new)},
        )

    def customer(self, customer_id: str) -> dict:
        row = self._conn.execute("SELECT id, full_name, phone FROM contacts WHERE id = %(c)s AND deleted_at IS NULL", {"c": customer_id}).fetchone()
        if row is None:
            raise KeyError(customer_id)
        return {"id": str(row["id"]), "name": row["full_name"] or "", "phone": "".join(ch for ch in str(row["phone"] or "") if ch.isdigit())[-10:]}

    def job_notes(self, job_id: str) -> str:
        row = self._conn.execute(
            "SELECT j.title, w.data FROM jobs j LEFT JOIN job_work w ON w.job_id = j.id WHERE j.id = %(j)s", {"j": job_id or None}
        ).fetchone()
        if row is None:
            return ""
        notes = [n.get("text", "") for n in (row["data"] or {}).get("notes", []) if not n.get("internal")]
        return " ".join([row["title"] or "", *notes]).strip()

    def suppressed(self, customer_id: str) -> bool:
        return self._conn.execute("SELECT 1 FROM job_records WHERE kind = 'suppress' AND idem_key = %(c)s", {"c": customer_id}).fetchone() is not None

    # --- estimates -------------------------------------------------------------------------------------------------------------

    def estimate(self, est_id: str) -> dict:
        row = self._conn.execute(f"{_SELECT} AND id = %(i)s", {"i": est_id}).fetchone()  # noqa: S608
        if row is None:
            raise KeyError(est_id)
        return {**row["doc"], "id": str(row["id"]), "status": row["status"], "version": row["version"], "supersedes": str(row["supersedes"] or "")}

    def _insert(self, doc: dict, version: int, supersedes: str | None) -> str:
        selected = next((o for o in doc["options"] if o["tier"] == doc.get("selected_tier")), doc["options"][0])
        row = self._conn.execute(
            """
            INSERT INTO quotes (tenant_id, contact_id, title, status, total_amount, doc, version, supersedes, valid_until, book_version)
            VALUES (app_tenant(), %(c)s, %(t)s, %(s)s, %(a)s, %(d)s::jsonb, %(v)s, %(p)s, %(u)s, %(b)s) RETURNING id
            """,
            {
                "c": doc["customer"]["id"],
                "t": f"Estimate: {doc.get('task', '')}"[:200],
                "s": doc["status"],
                "a": selected["total"],
                "d": json.dumps(doc),
                "v": version,
                "p": supersedes,
                "u": doc.get("valid_until"),
                "b": doc.get("book_version"),
            },
        ).fetchone()
        return str(row["id"])

    def _once(self, kind: str, key: str, make) -> str:
        """Runs `make` the first time this key is seen and returns the same estimate id every time after."""
        row = self._conn.execute("SELECT data FROM job_records WHERE kind = %(k)s AND idem_key = %(i)s", {"k": kind, "i": key}).fetchone()
        if row:
            return row["data"]["id"]
        new_id = make()
        self._record(kind, key, {"id": new_id})
        return new_id

    def _record(self, kind: str, key: str, data: dict) -> None:
        self._conn.execute(
            "INSERT INTO job_records (tenant_id, kind, idem_key, data) VALUES (app_tenant(), %(k)s, %(i)s, %(d)s::jsonb) ON CONFLICT DO NOTHING",
            {"k": kind, "i": key, "d": json.dumps(data, default=str)},
        )

    def create_estimate(self, record: dict, key: str) -> str:
        return self._once("estimate_create", key, lambda: self._insert({**record, "version": 1}, 1, None))

    def update_estimate(self, est_id: str, fields: dict) -> None:
        doc = {k: v for k, v in self.estimate(est_id).items() if k not in ("id", "version", "supersedes")}
        doc.update(copy.deepcopy(fields))
        selected = next((o for o in doc["options"] if o["tier"] == doc.get("selected_tier")), doc["options"][0])
        self._conn.execute(
            "UPDATE quotes SET doc = %(d)s::jsonb, status = %(s)s, total_amount = %(a)s, updated_at = now() WHERE id = %(i)s",
            {"d": json.dumps(doc), "s": doc["status"], "a": selected["total"], "i": est_id},
        )

    def set_status(self, est_id: str, status: str) -> None:
        self.update_estimate(est_id, {"status": status})

    def open_estimates(self) -> list[dict]:
        rows = self._conn.execute(f"{_SELECT} AND status = ANY(%(s)s)", {"s": list(_OPEN)}).fetchall()  # noqa: S608
        return [{**r["doc"], "id": str(r["id"]), "status": r["status"], "version": r["version"]} for r in rows]

    @staticmethod
    def _rebuild(est: dict, changes: dict, book: dict) -> dict:
        pct = float(changes.get("discount_pct", est.get("discount_pct", 0)))
        taxable = not est["customer"].get("tax_cert")
        customs = [line for line in est["options"][0]["lines"] if line["kind"] == "custom"]
        opts = pricebook.options(book, est["task"], pct, taxable)
        if customs:
            opts = [pricebook.with_custom(o, customs) for o in opts]
        return {**est, "options": opts, "discount_pct": pct, "book_version": book["version"]}

    def revise(self, est_id: str, changes: dict, book: dict, key: str) -> str:
        def make() -> str:
            old = self.estimate(est_id)
            doc = {k: v for k, v in self._rebuild(old, changes, book).items() if k not in ("id", "version", "supersedes", "superseded_by")}
            new_id = self._insert({**doc, "status": "draft"}, old["version"] + 1, est_id)
            self.update_estimate(est_id, {"status": "superseded", "superseded_by": new_id})
            return new_id

        return self._once("estimate_revise", key, make)

    def revise_in_place(self, est_id: str, changes: dict, book: dict, key: str) -> None:
        old = self.estimate(est_id)
        self.update_estimate(est_id, {k: v for k, v in self._rebuild(old, changes, book).items() if k not in ("id", "version", "supersedes")})

    def accept(self, est_id: str, tier: str, text: str, key: str) -> None:
        self.update_estimate(est_id, {"status": "accepted", "selected_tier": tier, "accepted_text": text})

    def link(self, est_id: str) -> str:
        return f"{_base()}/e/{est_id}"

    def deposit_link(self, est_id: str, amount: float) -> dict:
        return {"amount": amount, "link": f"{_base()}/d/{est_id}", "paid": False}

    def log_discount_request(self, est_id: str, pct: float, by: str, text: str, key: str) -> None:
        self._record("discount_request", key, {"estimate_id": est_id, "pct": pct, "by": by, "text": text})

    def refund(self, est_id: str, amount: float, key: str) -> None:
        self._record("deposit_refund", key, {"estimate_id": est_id, "amount": amount})
