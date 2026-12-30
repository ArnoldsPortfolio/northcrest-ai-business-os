"""Postgres adapter for job_execution: one `PgDesk` for everything the workflow reads and writes about a job.

The technician app's state (photos, checklist, signatures, notes, parts used, flags) lives in `job_work.data`, one row per job. Everything
else the workflow decides (safety reports, declinations, change orders, claims, equipment and inventory changes, invoice requests, and so
on) is an idempotent row in `job_records`: the same key never writes twice, so a retried step cannot double up. Closing a job sets
`jobs.status` to `completed`, the word the desk already shows.

Gaps, on purpose: there is no equipment or inventory table yet, so equipment changes and inventory adjustments are saved as records (not
applied to a stock count); a price book, part arrival times and temporary fixes come from the company's settings (`price_book`, `parts`); an
invoice request is a record the invoicing workflow does not read yet; certifications are the technician's `licenses`; photos are references,
not files.
"""

import json
from datetime import timedelta

from psycopg import Connection

from northcrest_workflows.job_execution import techapp

_DONE = ("completed", "paid", "closed")
_JOB = """
SELECT j.id, j.status, j.technician_id, j.skill, j.service, j.contact_id, c.full_name, c.phone, w.data
FROM jobs j LEFT JOIN contacts c ON c.id = j.contact_id LEFT JOIN job_work w ON w.job_id = j.id
WHERE j.deleted_at IS NULL
"""


class PgDesk:
    def __init__(self, conn: Connection, clock) -> None:
        self._conn, self._clock = conn, clock

    # --- reading ---------------------------------------------------------------------------------------------------------------

    def job(self, job_id: str) -> dict:
        row = self._conn.execute(f"{_JOB} AND j.id = %(i)s", {"i": job_id}).fetchone()  # noqa: S608
        if row is None:
            raise KeyError(job_id)
        data = dict(row["data"] or {})
        phone = "".join(ch for ch in str(row["phone"] or "") if ch.isdigit())[-10:]
        return {
            "trade": row["skill"],
            "job_type": row["service"],
            "equipment": [],
            "notes": [],
            "photos": {},
            "checklist": {},
            "signatures": {},
            "parts_used": [],
            **data,
            "id": str(row["id"]),
            "status": "closed" if row["status"] in _DONE else row["status"],
            "tech": str(row["technician_id"] or ""),
            "customer": {"id": str(row["contact_id"] or ""), "name": row["full_name"] or "", "phone": phone},
        }

    def history(self, customer_id: str) -> list[dict]:
        rows = self._conn.execute(f"{_JOB} AND j.contact_id = %(c)s AND w.data IS NOT NULL", {"c": customer_id}).fetchall()  # noqa: S608
        return [{"notes": list((r["data"] or {}).get("notes", []))} for r in rows]

    def warranty(self, equipment_ids: list[str]) -> str:
        found = set()
        for row in self._conn.execute("SELECT data FROM job_work").fetchall():
            for unit in (row["data"] or {}).get("equipment", []):
                if unit.get("id") in equipment_ids:
                    found.add(unit.get("warranty", "unknown"))
        return "active" if "active" in found else ("expired" if "expired" in found else "unknown")

    def truck_stock(self, tech: str) -> dict:
        rows = self._conn.execute("SELECT sku, qty FROM truck_stock WHERE technician_id = %(t)s", {"t": tech or None}).fetchall()
        return {r["sku"]: r["qty"] for r in rows}

    def _config(self, key: str) -> dict:
        row = self._conn.execute("SELECT config->%(k)s AS v FROM tenants WHERE id = app_tenant()", {"k": key}).fetchone()
        return dict((row or {}).get("v") or {})

    def eta(self, sku: str):
        return (self._config("parts").get(sku) or {}).get("eta_days")

    def temp_fix(self, sku: str) -> str:
        return str((self._config("parts").get(sku) or {}).get("temp_fix", ""))

    def price_lines(self, problem: str) -> list[dict]:
        return list(self._config("price_book").get(problem, []))

    def certified(self, tech: str, cert: str) -> bool:
        row = self._conn.execute("SELECT licenses, skills FROM technicians WHERE id = %(t)s", {"t": tech or None}).fetchone()
        return bool(row) and (cert in (row["licenses"] or []) or f"license:{cert}" in (row["skills"] or []))

    def find_original(self, job_id: str, days: int):
        row = self._conn.execute(
            """
            SELECT o.id FROM jobs j JOIN jobs o ON o.contact_id = j.contact_id AND o.id <> j.id AND o.deleted_at IS NULL
            WHERE j.id = %(j)s AND o.status = ANY(%(done)s) AND o.created_at > %(since)s ORDER BY o.created_at DESC LIMIT 1
            """,
            {"j": job_id, "done": list(_DONE), "since": self._clock.now() - timedelta(days=days)},
        ).fetchone()
        return str(row["id"]) if row else None

    def duplicates(self, customer_id: str) -> list[dict]:
        seen: dict[str, str] = {}
        out: list[dict] = []
        for row in self._conn.execute(f"{_JOB} AND j.contact_id = %(c)s AND w.data IS NOT NULL ORDER BY j.created_at", {"c": customer_id}).fetchall():  # noqa: S608
            for unit in (row["data"] or {}).get("equipment", []):
                serial = unit.get("serial")
                if serial and serial in seen and seen[serial] != unit["id"]:
                    out.append({"keep": seen[serial], "drop": unit["id"]})
                elif serial:
                    seen[serial] = unit["id"]
        return out

    def suppressed(self, customer_id: str) -> bool:
        return self._conn.execute("SELECT 1 FROM job_records WHERE kind = 'suppress' AND idem_key = %(c)s", {"c": customer_id}).fetchone() is not None

    # --- writing ---------------------------------------------------------------------------------------------------------------

    def _patch(self, job_id: str, change) -> None:
        """Read-change-write one job's app state under a row lock, so two writers on one job take turns."""
        self._conn.execute("INSERT INTO job_work (tenant_id, job_id) VALUES (app_tenant(), %(j)s) ON CONFLICT DO NOTHING", {"j": job_id})
        row = self._conn.execute("SELECT data FROM job_work WHERE job_id = %(j)s FOR UPDATE", {"j": job_id}).fetchone()
        data = dict(row["data"] or {})
        change(data)
        self._conn.execute("UPDATE job_work SET data = %(d)s::jsonb, updated_at = now() WHERE job_id = %(j)s", {"d": json.dumps(data), "j": job_id})

    def _record(self, kind: str, job_id: str | None, key: str, data: dict) -> bool:
        """True when this key is new. The same key a second time writes nothing."""
        row = self._conn.execute(
            "INSERT INTO job_records (tenant_id, job_id, kind, idem_key, data) VALUES (app_tenant(), %(j)s, %(k)s, %(i)s, %(d)s::jsonb) "
            "ON CONFLICT (tenant_id, kind, idem_key) DO NOTHING RETURNING id",
            {"j": job_id, "k": kind, "i": key, "d": json.dumps(data, default=str)},
        ).fetchone()
        return row is not None

    def set_flag(self, job_id: str, flag: str, value) -> None:
        self._patch(job_id, lambda d: d.__setitem__(flag, value))

    def set_billing(self, job_id: str, state: str) -> None:
        self.set_flag(job_id, "billing", state)

    def set_status(self, job_id: str, status: str, key: str) -> None:
        self._conn.execute("UPDATE jobs SET status = %(s)s WHERE id = %(j)s", {"s": "completed" if status == "closed" else status, "j": job_id})

    def save_report_draft(self, job_id: str, text: str, key: str) -> None:
        self.set_flag(job_id, "report_draft", text)

    def update_equipment(self, equipment_id: str, fields: dict, key: str) -> None:
        self._record("equipment_update", None, f"{key}:{equipment_id}", {"equipment_id": equipment_id, **fields})

    def inventory_adjust(self, sku: str, qty: int, key: str) -> None:
        self._record("inventory_adjust", None, key, {"sku": sku, "qty": qty})

    def request_invoice(self, job_id: str, key: str) -> None:
        self._record("invoice_request", job_id, key, {})

    def safety_report(self, job_id: str, details: dict, key: str) -> None:
        self._record("safety_report", job_id, key, details)

    def record_declination(self, job_id: str, reason: str, signature, key: str) -> None:
        self._record("declination", job_id, key, {"reason": reason, "signature": signature})

    def link_callback(self, job_id: str, original: str, key: str) -> None:
        self._record("callback", job_id, key, {"original": original})

    def draft_estimate(self, job_id: str, lines: list[dict], key: str) -> None:
        self._record("estimate_draft", job_id, key, {"lines": lines})

    def write_log(self, entry: dict, key: str) -> None:
        self._record("refrigerant_log", entry.get("job_id"), key, entry)

    def merge_equipment(self, keep: str, drop: str, key: str) -> None:
        self._record("equipment_merge", None, key, {"keep": keep, "drop": drop})

    def apply_change_order(self, job_id: str, change: dict, key: str) -> None:
        self._record("change_order", job_id, key, change)

    def apply_substitution(self, job_id: str, sub: dict, key: str) -> None:
        self._record("substitution", job_id, key, sub)

    def submit_claim(self, claim: dict, key: str) -> None:
        self._record("warranty_claim", claim.get("job_id"), key, claim)

    def suppress(self, customer_id: str) -> None:
        self._record("suppress", None, customer_id, {})

    def sync(self, job_id: str, events: list[dict]):
        applied, conflicts, duplicates = [], [], []

        def change(data: dict) -> None:
            fields = data.setdefault("fields", {})
            for event in sorted(events, key=lambda e: e.get("client_ts", "")):
                slot = fields.setdefault(event["field"], {"value": None, "version": 0})
                if self._seen(event["id"]) or (slot["value"] == event["value"] and slot["version"] > 0):
                    duplicates.append(event["id"])
                elif event.get("base_version", 0) == slot["version"]:
                    slot.update(value=event["value"], version=slot["version"] + 1)
                    self._record("sync_event", job_id, event["id"], {})
                    applied.append(event["id"])
                else:
                    conflicts.append({"id": event["id"], "field": event["field"], "server": slot["value"], "client": event["value"]})

        self._patch(job_id, change)
        return applied, conflicts, duplicates

    def _seen(self, event_id: str) -> bool:
        return self._conn.execute("SELECT 1 FROM job_records WHERE kind = 'sync_event' AND idem_key = %(i)s", {"i": event_id}).fetchone() is not None

    # --- the technician app ----------------------------------------------------------------------------------------------------

    def apply_action(self, kind: str, body: dict) -> dict:
        """One technician app action. The client id makes a replay a no-op, so an offline queue can resend safely."""
        action = techapp.validate_action(kind, body)
        if not self._record("app_action", action.job_id, action.id, {"kind": kind}):
            return {"applied": False, "duplicate": True}
        if kind == "check_in":
            self._conn.execute("UPDATE jobs SET checked_in_at = %(t)s, status = 'arrived' WHERE id = %(j)s", {"t": self._clock.now(), "j": action.job_id})
        else:
            self._patch(action.job_id, lambda d: _apply(d, kind, action, self._clock.now().isoformat()))
        return {"applied": True, "duplicate": False}


def _apply(data: dict, kind: str, a, now: str) -> None:
    if kind == "check_out":
        data["checked_out_at"] = now
    elif kind == "photo":
        data.setdefault("photos", {}).setdefault(a.kind, []).append(a.ref)
    elif kind == "checklist":
        data.setdefault("checklist", {})[a.item] = a.done
    elif kind == "note":
        data.setdefault("notes", []).append({"text": a.text, "internal": a.internal, "at": now})
    elif kind == "part":
        target = "substitutions_pending" if a.substitute_for else "parts_used"  # a substitution needs approval before it is counted
        data.setdefault(target, []).append({"sku": a.sku, "qty": a.qty, **({"substitute_for": a.substitute_for} if a.substitute_for else {})})
    elif kind == "signature":
        data.setdefault("signatures", {})[a.kind] = {"ref": a.ref, "amount": a.amount} if a.kind == "change_order" else a.ref
