"""Fake outside world for book_and_triage scenarios. Nothing real is called or sent. One lock makes `hold` all-or-nothing, like the database."""

import threading
from datetime import datetime, time

from northcrest_workflows.book_and_triage.workflow import WORKFLOW, BookAndTriage


class World:
    def __init__(self, config: dict, clock) -> None:
        self.cfg, self.clock = config, clock
        self.texts: list[dict] = []
        self.pages: list[dict] = []
        self.kpi: list[dict] = []
        self.holds: dict[str, dict] = {}
        self.booked: dict[str, str] = {}
        self.fees: list[dict] = []
        self.moved: list[dict] = []
        self.payer_records: list[dict] = []
        self.queue: list[dict] = []
        self._lock = threading.Lock()
        self.cancelled: set[str] = set(config.get("cancelled_slots", []))

    # Calendar
    def offer(self, tech_ids: list[str], limit: int) -> list[dict]:
        out = []
        for slot in self.cfg.get("slots", []):
            if slot["tech"] in tech_ids and self._free(slot["id"]):
                out.append(slot)
        return out[:limit]

    def _free(self, slot_id: str) -> bool:
        held = self.holds.get(slot_id)
        live = held is not None and held["until"] > self.clock()
        return slot_id not in self.booked and not live

    def hold(self, slot_id: str, run_id: str, until: datetime) -> bool:
        with self._lock:
            held = self.holds.get(slot_id)
            if slot_id in self.booked or (held and held["until"] > self.clock() and held["run"] != run_id):
                return False
            self.holds[slot_id] = {"run": run_id, "until": until}
            return True

    def release(self, slot_id: str, run_id: str) -> None:
        if self.holds.get(slot_id, {}).get("run") == run_id:
            del self.holds[slot_id]

    def book(self, slot_id: str, run_id: str) -> None:
        self.booked[slot_id] = run_id
        self.holds.pop(slot_id, None)

    def is_booked(self, slot_id: str, run_id: str) -> bool:
        return self.booked.get(slot_id) == run_id and slot_id not in self.cancelled

    def apply_fee(self, job_id: str, amount: float, key: str) -> None:
        self.fees.append({"job_id": job_id, "amount": amount})

    def move(self, job_id: str, to: str, key: str) -> None:
        self.moved.append({"job_id": job_id, "to": to})

    # Technicians and prices
    def zone(self, postal: str) -> str | None:
        return self.cfg.get("zones", {}).get(postal)

    def qualified(self, skill: str, licence: str, zone: str | None, equipment: str) -> list[dict]:
        out = []
        for tech in self.cfg.get("techs", []):
            ok = (not skill or skill in tech["skills"]) and (not licence or licence in tech.get("licenses", []))
            ok = ok and zone is not None and zone in tech["zones"] and (not equipment or equipment in tech.get("equipment", [equipment]))
            if ok:
                out.append(tech)
        return out

    def fee(self, kind: str) -> float:
        return self.cfg.get("fees", {"trip": 89, "diagnostic": 129, "no_show": 75, "late_cancel": 75})[kind]

    # Consent, texts, pager, events, payers
    def status(self, phone: str) -> str:
        return self.cfg.get("consent", {}).get(phone, self.cfg.get("default_consent", "ok"))

    def send(self, to: str, body: str, key: str) -> dict:
        self.texts.append({"to": to, "body": body})
        return {"id": f"sms{len(self.texts)}"}

    def page(self, summary: dict) -> None:
        self.pages.append(summary)

    def emit(self, name: str, data: dict) -> None:
        self.kpi.append({"name": name, **data})

    def record(self, payer: dict) -> None:
        self.payer_records.append(payer)

    # Reminders
    def schedule(self, item: dict) -> None:
        self.queue.append({**item, "id": len(self.queue), "done": False})

    def due(self, now: datetime) -> list[dict]:
        return [r for r in self.queue if not r["done"] and r["at"] <= now]

    def mark(self, item_id: int, sent: bool) -> None:
        self.queue[item_id]["done"] = True

    # Clock
    def now(self) -> datetime:
        return self.clock()

    def is_open(self, when: datetime) -> bool:
        return time(8) <= when.time().replace(tzinfo=None) < time(18)

    def observe(self) -> dict:
        return {
            "texts": self.texts,
            "pages": self.pages,
            "kpi": [e["name"] for e in self.kpi],
            "kpi_events": self.kpi,
            "holds": {k: v["run"] for k, v in self.holds.items()},
            "booked": sorted(self.booked),
            "fees": self.fees,
            "moved": self.moved,
            "payers": self.payer_records,
            "reminders": [r["kind"] for r in self.queue],
        }


def build(config: dict, clock):
    world = World(config, clock)
    flow = BookAndTriage(world, world, world, world, world, world, world, world, world, world)
    return WORKFLOW, flow.handlers(), flow.context, world
