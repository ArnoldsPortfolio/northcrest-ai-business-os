"""Fake outside world for job_execution scenarios. Nothing real is called or sent."""

import copy

from northcrest_workflows.job_execution import rules
from northcrest_workflows.job_execution.workflow import WORKFLOW, JobExecution


class World:
    def __init__(self, config: dict, clock) -> None:
        self.cfg, self.clock = config, clock
        self.jobs = {j["id"]: copy.deepcopy(j) for j in config.get("jobs", [])}
        self.texts: list[dict] = []
        self.pages: list[dict] = []
        self.kpi: list[dict] = []
        self.invoices: list[str] = []
        self.inventory: dict[str, int] = {}
        self.equipment_updates: dict[str, dict] = {}
        self.logs: list[dict] = []
        self.estimates: list[dict] = []
        self.claims: list[dict] = []
        self.declinations: list[dict] = []
        self.safety_reports: list[dict] = []
        self.callbacks: list[dict] = []
        self.change_orders: list[dict] = []
        self.merges: list[dict] = []
        self.substitutions: list[dict] = []
        self.reports: dict[str, str] = {}
        self.muted: set[str] = set(config.get("suppressed", []))
        self.seen_events: set[str] = set()

    # Jobs
    def job(self, job_id: str) -> dict:
        return copy.deepcopy(self.jobs[job_id])

    def set_flag(self, job_id: str, flag: str, value) -> None:
        self.jobs[job_id][flag] = value

    def set_status(self, job_id: str, status: str, key: str) -> None:
        self.jobs[job_id]["status"] = status

    def set_billing(self, job_id: str, state: str) -> None:
        self.jobs[job_id]["billing"] = state

    def history(self, customer_id: str) -> list[dict]:
        return copy.deepcopy(self.cfg.get("history", {}).get(customer_id, []))

    def warranty(self, equipment_ids: list[str]) -> str:
        states = {self.cfg.get("warranty", {}).get(e, "unknown") for e in equipment_ids}
        return "active" if "active" in states else ("expired" if "expired" in states else "unknown")

    def truck_stock(self, tech: str) -> dict:
        return dict(self.cfg.get("stock", {}).get(tech, {}))

    def eta(self, sku: str):
        return self.cfg.get("eta", {}).get(sku)

    def temp_fix(self, sku: str) -> str:
        return self.cfg.get("temp_fix", {}).get(sku, "")

    def certified(self, tech: str, cert: str) -> bool:
        return cert in self.cfg.get("certs", {}).get(tech, [])

    def find_original(self, job_id: str, days: int):
        return self.cfg.get("originals", {}).get(job_id)

    def price_lines(self, problem: str) -> list[dict]:
        return copy.deepcopy(self.cfg.get("price_book", {}).get(problem, []))

    def duplicates(self, customer_id: str) -> list[dict]:
        return copy.deepcopy(self.cfg.get("duplicates", {}).get(customer_id, []))

    # Writes
    def save_report_draft(self, job_id: str, text: str, key: str) -> None:
        self.reports[job_id] = text

    def update_equipment(self, equipment_id: str, fields: dict, key: str) -> None:
        self.equipment_updates.setdefault(equipment_id, {}).update(fields)

    def inventory_adjust(self, sku: str, qty: int, key: str) -> None:
        self.inventory[sku] = self.inventory.get(sku, 0) + qty

    def request_invoice(self, job_id: str, key: str) -> None:
        self.invoices.append(job_id)

    def safety_report(self, job_id: str, details: dict, key: str) -> None:
        self.safety_reports.append({"job_id": job_id, **details})

    def record_declination(self, job_id: str, reason: str, signature, key: str) -> None:
        self.declinations.append({"job_id": job_id, "reason": reason, "signature": signature})

    def link_callback(self, job_id: str, original: str, key: str) -> None:
        self.callbacks.append({"job_id": job_id, "original": original})

    def draft_estimate(self, job_id: str, lines: list[dict], key: str) -> None:
        self.estimates.append({"job_id": job_id, "lines": lines, "sent": False})

    def write_log(self, entry: dict, key: str) -> None:
        self.logs.append(entry)

    def merge_equipment(self, keep: str, drop: str, key: str) -> None:
        self.merges.append({"keep": keep, "drop": drop})

    def apply_change_order(self, job_id: str, change: dict, key: str) -> None:
        self.change_orders.append({"job_id": job_id, **change})

    def apply_substitution(self, job_id: str, sub: dict, key: str) -> None:
        self.substitutions.append({"job_id": job_id, **sub})

    def submit_claim(self, claim: dict, key: str) -> None:
        self.claims.append(claim)

    def suppress(self, customer_id: str) -> None:
        self.muted.add(customer_id)

    def suppressed(self, customer_id: str) -> bool:
        return customer_id in self.muted

    def sync(self, job_id: str, events: list[dict]):
        fields = self.jobs[job_id].setdefault("fields", {})
        applied, conflicts, duplicates = [], [], []
        for event in sorted(events, key=lambda e: e.get("client_ts", "")):
            slot = fields.setdefault(event["field"], {"value": None, "version": 0})
            if event["id"] in self.seen_events or slot["value"] == event["value"] and slot["version"] > 0:
                duplicates.append(event["id"])
            elif event.get("base_version", 0) == slot["version"]:
                slot.update(value=event["value"], version=slot["version"] + 1)
                self.seen_events.add(event["id"])
                applied.append(event["id"])
            else:
                conflicts.append({"id": event["id"], "field": event["field"], "server": slot["value"], "client": event["value"]})
        return applied, conflicts, duplicates

    # Consent, texts, pager, events, clock
    def status(self, phone: str) -> str:
        return self.cfg.get("consent", {}).get(phone, self.cfg.get("default_consent", "ok"))

    def send(self, to: str, body: str, key: str) -> dict:
        self.texts.append({"to": to, "body": body})
        return {"id": f"sms{len(self.texts)}"}

    def page(self, summary: dict) -> None:
        self.pages.append(summary)

    def emit(self, name: str, data: dict) -> None:
        self.kpi.append({"name": name, **data})

    def now(self):
        return self.clock()

    # Scenario helpers: a technician or supervisor acting in the app, outside the engine
    def fill(self, job_id: str) -> None:
        job = self.jobs[job_id]
        job["photos"] = {k: ["ref"] for k in (*rules.BASE_PHOTOS, "data_plate")}
        job["checklist"] = {item: True for item in rules.checklist_for(job.get("trade", ""), job.get("job_type", ""))}
        job.setdefault("signatures", {})["completion"] = "sig-complete"

    def sign(self, job_id: str, kind: str, amount=None) -> None:
        self.jobs[job_id].setdefault("signatures", {})[kind] = {"ref": f"sig-{kind}", "amount": amount} if kind == "change_order" else f"sig-{kind}"

    def resolve_hazard(self, job_id: str, how: str) -> None:
        self.jobs[job_id]["hazard_resolution"] = how

    def observe(self) -> dict:
        return {
            "texts": self.texts,
            "pages": self.pages,
            "kpi": [e["name"] for e in self.kpi],
            "kpi_events": self.kpi,
            "statuses": {j: v.get("status", "open") for j, v in self.jobs.items()},
            "billing": {j: v.get("billing", "") for j, v in self.jobs.items()},
            "flags": {j: {k: v.get(k) for k in ("hazard_open", "dispute_flag", "qa_review", "permit_ok", "refrigerant_logged")} for j, v in self.jobs.items()},
            "invoices": self.invoices,
            "inventory": self.inventory,
            "equipment": self.equipment_updates,
            "logs": self.logs,
            "estimates": self.estimates,
            "claims": self.claims,
            "declinations": self.declinations,
            "safety_reports": self.safety_reports,
            "callbacks": self.callbacks,
            "change_orders": self.change_orders,
            "merges": self.merges,
            "substitutions": self.substitutions,
            "reports": self.reports,
            "suppressed": sorted(self.muted),
            "fields": {j: {f: slot["value"] for f, slot in v.get("fields", {}).items()} for j, v in self.jobs.items()},
        }


def build(config: dict, clock):
    world = World(config, clock)
    flow = JobExecution(world, world, world, world, world, world)
    return WORKFLOW, flow.handlers(), flow.context, world
