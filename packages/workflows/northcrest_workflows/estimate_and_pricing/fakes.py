"""Fake outside world for estimate_and_pricing scenarios. Nothing real is called or sent."""

import copy

from northcrest_workflows.estimate_and_pricing import pricebook
from northcrest_workflows.estimate_and_pricing.workflow import WORKFLOW, EstimateAndPricing


class World:
    def __init__(self, config: dict, clock) -> None:
        self.cfg, self.clock = config, clock
        self.books = [copy.deepcopy(pricebook.DEFAULT_BOOK)]
        self.books[0].update(config.get("book_changes", {}))
        self.estimates: dict[str, dict] = {}
        self.texts: list[dict] = []
        self.kpi: list[dict] = []
        self.refunds: list[dict] = []
        self.discount_requests: list[dict] = []
        self.muted: set[str] = set(config.get("suppressed", []))
        self._n = 0

    # Price book
    def book(self) -> dict:
        return copy.deepcopy(self.books[-1])

    def save_book(self, new: dict, key: str) -> None:
        self.books.append(copy.deepcopy(new))

    # Customers and jobs
    def customer(self, customer_id: str) -> dict:
        return dict(self.cfg.get("customers", {}).get(customer_id, {"id": customer_id, "name": "Sam Ortiz", "phone": "5550100200"}))

    def job_notes(self, job_id: str) -> str:
        return self.cfg.get("job_notes", {}).get(job_id, "")

    def suppressed(self, customer_id: str) -> bool:
        return customer_id in self.muted

    # Estimates
    def create_estimate(self, record: dict, key: str) -> str:
        self._n += 1
        est_id = f"est{self._n}"
        self.estimates[est_id] = {**copy.deepcopy(record), "id": est_id, "version": 1}
        return est_id

    def estimate(self, est_id: str) -> dict:
        return copy.deepcopy(self.estimates[est_id])

    def update_estimate(self, est_id: str, fields: dict) -> None:
        self.estimates[est_id].update(copy.deepcopy(fields))

    def set_status(self, est_id: str, status: str) -> None:
        self.estimates[est_id]["status"] = status

    def open_estimates(self) -> list[dict]:
        return [copy.deepcopy(e) for e in self.estimates.values() if e["status"] in ("sent", "opened")]

    def _rebuild(self, est: dict, changes: dict, book: dict) -> dict:
        pct = float(changes.get("discount_pct", est.get("discount_pct", 0)))
        taxable = not est["customer"].get("tax_cert")
        customs = [line for line in est["options"][0]["lines"] if line["kind"] == "custom"]
        opts = pricebook.options(book, est["task"], pct, taxable)
        if customs:
            opts = [pricebook.with_custom(o, customs) for o in opts]
        return {**est, "options": opts, "discount_pct": pct, "book_version": book["version"]}

    def revise(self, est_id: str, changes: dict, book: dict, key: str) -> str:
        old = self.estimates[est_id]
        self._n += 1
        new_id = f"est{self._n}"
        self.estimates[new_id] = {**self._rebuild(old, changes, book), "id": new_id, "version": old["version"] + 1, "status": "draft", "supersedes": est_id}
        old["status"], old["superseded_by"] = "superseded", new_id
        return new_id

    def revise_in_place(self, est_id: str, changes: dict, book: dict, key: str) -> None:
        self.estimates[est_id] = self._rebuild(self.estimates[est_id], changes, book)

    def accept(self, est_id: str, tier: str, text: str, key: str) -> None:
        self.estimates[est_id].update(status="accepted", selected_tier=tier, accepted_text=text)

    def link(self, est_id: str) -> str:
        return f"https://pay.example.test/e/{est_id}"

    def deposit_link(self, est_id: str, amount: float) -> dict:
        return {"amount": amount, "link": f"https://pay.example.test/d/{est_id}", "paid": False}

    def log_discount_request(self, est_id: str, pct: float, by: str, text: str, key: str) -> None:
        self.discount_requests.append({"estimate_id": est_id, "pct": pct, "by": by, "text": text})

    def refund(self, est_id: str, amount: float, key: str) -> None:
        self.refunds.append({"estimate_id": est_id, "amount": amount})

    # Consent, texts, events, clock
    def status(self, phone: str) -> str:
        return self.cfg.get("consent", {}).get(phone, self.cfg.get("default_consent", "ok"))

    def send(self, to: str, body: str, key: str) -> dict:
        self.texts.append({"to": to, "body": body})
        return {"id": f"sms{len(self.texts)}"}

    def emit(self, name: str, data: dict) -> None:
        self.kpi.append({"name": name, **data})

    def now(self):
        return self.clock()

    # Scenario helpers: the customer or the world acting outside the engine
    def open_estimate(self, est_id: str) -> None:
        self.estimates[est_id]["status"] = "opened"

    def pay_deposit(self, est_id: str) -> None:
        self.estimates[est_id]["deposit"]["paid"] = True

    def raise_part_cost(self, code: str, factor: float) -> None:
        book = self.book()
        for parts in book["tasks"][code]["parts"].values():
            for part in parts:
                part["cost"] = round(part["cost"] * factor, 2)
        book["version"] += 1
        self.books.append(book)

    @staticmethod
    def _brief(est: dict) -> dict:
        dep = (est.get("deposit") or {}).get("amount")
        return {
            "status": est["status"],
            "version": est["version"],
            "tier": est.get("selected_tier"),
            "superseded_by": est.get("superseded_by", ""),
            "deposit": dep,
        }

    def observe(self) -> dict:
        return {
            "texts": self.texts,
            "kpi": [e["name"] for e in self.kpi],
            "kpi_events": self.kpi,
            "estimates": {i: self._brief(e) for i, e in self.estimates.items()},
            "totals": {i: {o["tier"]: o["total"] for o in e["options"]} for i, e in self.estimates.items()},
            "refunds": self.refunds,
            "discount_requests": self.discount_requests,
            "book_versions": [b["version"] for b in self.books],
            "book_labor_rate": self.books[-1]["labor_rate"],
        }


def build(config: dict, clock):
    world = World(config, clock)
    flow = EstimateAndPricing(world, world, world, world, world)
    return WORKFLOW, flow.handlers(), flow.context, world
