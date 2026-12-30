"""Fake outside world for recurring_revenue_and_reputation scenarios. Nothing real is sent, posted or changed."""

import copy

from northcrest_workflows.recurring_revenue_and_reputation.workflow import WORKFLOW, RecurringRevenue


class World:
    def __init__(self, config: dict, clock) -> None:
        self.cfg, self.clock = config, clock
        self.people = {c["id"]: {"phone": "5550100200", **c} for c in config.get("customers", [])}
        self.plan_rows = {p["id"]: copy.deepcopy(p) for p in config.get("plans", [])}
        self.price = config.get("plan_price", 29.0)
        self.texts: list[dict] = []
        self.kpi: list[dict] = []
        self.replies: list[dict] = []
        self.reports: list[dict] = []
        self.credits: list[dict] = []
        self.enrollments: list[dict] = []
        self.proposals: list[dict] = []
        self.ad_spend: list[float] = []
        self.stopped: set[str] = set(config.get("stopped", []))
        self.consent_cfg: dict = dict(config.get("consent", {}))
        self._n = 0

    # People and jobs
    def customer(self, customer_id: str) -> dict:
        return dict(self.people.get(customer_id, {"id": customer_id, "name": "Sam Ortiz", "phone": "5550100200"}))

    def customers(self) -> list[dict]:
        return [dict(c) for c in self.people.values()]

    def job(self, job_id: str) -> dict:
        return dict(self.cfg.get("jobs", {}).get(job_id, {}))

    def invoice_paid(self, job_id: str) -> bool:
        return job_id in self.cfg.get("paid_jobs", [])

    def enrolled(self, customer_id: str) -> bool:
        active = any(p["customer"]["id"] == customer_id and p["status"] == "active" for p in self.plan_rows.values())
        return active or bool(self.people.get(customer_id, {}).get("enrolled"))

    def excluded(self, customer_id: str) -> str:
        """Why a customer must not get any marketing: a dispute, an open callback, or STOP. An empty string means they may."""
        if customer_id in self.stopped:
            return "stopped"
        if customer_id in self.cfg.get("disputes", []):
            return "dispute"
        return "open_callback" if customer_id in self.cfg.get("open_callbacks", []) else ""

    def suppress_all(self, customer_id: str) -> None:
        self.stopped.add(customer_id)
        self.consent_cfg[self.customer(customer_id)["phone"]] = "stop"

    # Capacity and history
    def utilization(self, window: str) -> float:
        return self.cfg.get("utilization", 0.5)

    def monthly_volume(self) -> dict:
        return dict(self.cfg.get("monthly_volume", {}))

    # Plans
    def plan(self, plan_id: str) -> dict:
        row = copy.deepcopy(self.plan_rows[plan_id])
        row["customer"] = self.customer(row["customer"]["id"] if isinstance(row["customer"], dict) else row["customer"])
        return row

    def plans(self) -> list[dict]:
        return [copy.deepcopy(p) for p in self.plan_rows.values()]

    def plan_price(self) -> float:
        return self.price

    def plan_link(self) -> str:
        return "https://plan.example.test/join"

    def booking_link(self) -> str:
        return "https://book.example.test/tuneup"

    def review_link(self) -> str:
        return "https://reviews.example.test/northcrest"

    def enroll(self, customer_id: str, price: float, key: str) -> str:
        self._n += 1
        plan_id = f"plan{self._n}"
        self.enrollments.append({"plan_id": plan_id, "customer_id": customer_id, "monthly": price})
        self.plan_rows[plan_id] = {"id": plan_id, "customer": {"id": customer_id}, "status": "active", "monthly": price, "renews_on": "2027-12-30"}
        return plan_id

    def propose_visit(self, plan_id: str, key: str) -> str:
        slot = "2027-01-12"
        self.proposals.append({"plan_id": plan_id, "date": slot})
        return slot

    def plan_credit(self, plan_id: str, amount: float, key: str) -> None:
        self.credits.append({"plan_id": plan_id, "amount": amount})

    def hold_plan(self, plan_id: str, reason: str) -> None:
        self.plan_rows[plan_id]["status"] = "pending_transfer"

    def cancel_plan(self, plan_id: str, reason: str, key: str) -> None:
        self.plan_rows[plan_id]["status"] = "cancelled"

    def set_plan_price(self, price: float, key: str) -> None:
        self.price = price

    def set_ad_spend(self, monthly: float, key: str) -> None:
        self.ad_spend.append(monthly)

    # Reviews
    def known_reviewer(self, name: str) -> bool:
        return name in self.cfg.get("known_reviewers", [])

    def draft_report(self, review_id: str, reason: str, key: str) -> None:
        self.reports.append({"review_id": review_id, "reason": reason, "submitted": False})

    def post_reply(self, review_id: str, text: str, key: str) -> None:
        self.replies.append({"review_id": review_id, "text": text})

    # Consent, texts, events, clock
    def status(self, phone: str) -> str:
        return self.consent_cfg.get(phone, self.cfg.get("default_consent", "ok"))

    def send(self, to: str, body: str, key: str) -> dict:
        self.texts.append({"to": to, "body": body})
        return {"id": f"sms{len(self.texts)}"}

    def emit(self, name: str, data: dict) -> None:
        self.kpi.append({"name": name, **data})

    def now(self):
        return self.clock()

    # Scenario helpers: a person or customer acting outside the engine
    def customer_stops(self, customer_id: str) -> None:
        self.suppress_all(customer_id)

    def open_dispute(self, customer_id: str) -> None:
        self.cfg.setdefault("disputes", []).append(customer_id)

    def plan_renewed(self, plan_id: str) -> None:
        self.plan_rows[plan_id]["renewed"] = True

    def observe(self) -> dict:
        return {
            "texts": self.texts,
            "kpi": [e["name"] for e in self.kpi],
            "kpi_events": self.kpi,
            "replies": self.replies,
            "platform_reports": self.reports,
            "goodwill_credits": self.credits,
            "enrollments": self.enrollments,
            "visit_proposals": self.proposals,
            "ad_spend": self.ad_spend,
            "plan_price": self.price,
            "plan_status": {i: p["status"] for i, p in self.plan_rows.items()},
            "stopped": sorted(self.stopped),
        }


def build(config: dict, clock):
    world = World(config, clock)
    flow = RecurringRevenue(world, world, world, world, world)
    return WORKFLOW, flow.handlers(), flow.context, world
