"""Fake outside world for dispatch_and_schedule scenarios, plus a seeded day generator for the scheduler tests. Nothing real is called or sent."""

import copy
import random
from datetime import datetime, timedelta, timezone

from northcrest_workflows.dispatch_and_schedule.workflow import WORKFLOW, DispatchAndSchedule


class World:
    def __init__(self, config: dict, clock) -> None:
        self.cfg, self.clock = config, clock
        self.tech_rows = copy.deepcopy(config.get("techs", []))
        self.job_rows = {j["id"]: copy.deepcopy(j) for j in config.get("jobs", [])}
        self.texts: list[dict] = []
        self.pages: list[dict] = []
        self.kpi: list[dict] = []
        self.fees: list[dict] = []

    # Board
    def job(self, job_id: str) -> dict:
        return copy.deepcopy(self.job_rows[job_id])

    def customer(self, job_id: str) -> dict:
        return dict(self.job_rows[job_id].get("customer", {}))

    def open_jobs(self, day: str) -> list[dict]:
        return [j for j in self.job_rows.values() if not j.get("tech") and j.get("status") != "done"]

    def assigned_tech(self, job_id: str) -> str:
        return self.job_rows[job_id].get("tech") or ""

    def assign(self, job_id: str, techs: list[str], key: str) -> None:
        self.job_rows[job_id].update({"tech": techs[0], "techs": list(techs), "status": "scheduled"})

    def unassign(self, job_id: str, key: str) -> None:
        self.job_rows[job_id].update({"tech": None, "techs": []})

    def defer(self, job_id: str, key: str) -> None:
        self.job_rows[job_id].update({"tech": None, "techs": [], "status": "deferred"})

    def jobs_for(self, tech_id: str, day: str) -> list[dict]:
        return [self._mini(j) for j in self.job_rows.values() if tech_id in (j.get("techs") or [j.get("tech")]) and j.get("status") != "done"]

    def assigned_jobs(self) -> list[dict]:
        return [copy.deepcopy(j) for j in self.job_rows.values() if j.get("tech") and j.get("status") == "scheduled"]

    def jobs_day(self, day: str) -> list[dict]:
        return [copy.deepcopy(j) for j in self.job_rows.values()]

    def apply_fee(self, job_id: str, amount: float, key: str) -> None:
        self.fees.append({"job_id": job_id, "amount": amount})

    @staticmethod
    def _mini(job: dict) -> dict:
        return {"id": job["id"], "start": job["start"], "end": job["end"], "priority": job.get("priority", "P3")}

    # Roster: each technician's day is rebuilt from the board, so both views always agree.
    def techs(self, day: str) -> list[dict]:
        out = []
        for row in self.tech_rows:
            tech = copy.deepcopy(row)
            tech["jobs"] = self.jobs_for(tech["id"], day)
            out.append(tech)
        return out

    def matrix(self) -> dict:
        return self.cfg.get("matrix", {})

    def fee(self, kind: str) -> float:
        return self.cfg.get("fees", {"trip": 89})[kind]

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

    def now(self) -> datetime:
        return self.clock()

    # Scenario helpers (called by the `world` scenario event: a person acting on the board outside the engine)
    def human_assign(self, job_id: str, tech_id: str) -> None:
        self.assign(job_id, [tech_id], "human")

    def check_in(self, job_id: str) -> None:
        self.job_rows[job_id]["checked_in"] = True

    def mark_done(self, job_id: str) -> None:
        self.job_rows[job_id]["status"] = "done"

    def observe(self) -> dict:
        return {
            "texts": self.texts,
            "pages": self.pages,
            "kpi": [e["name"] for e in self.kpi],
            "kpi_events": self.kpi,
            "assignments": {j["id"]: j.get("techs") or [] for j in self.job_rows.values() if j.get("tech")},
            "unassigned": sorted(j["id"] for j in self.job_rows.values() if not j.get("tech")),
            "statuses": {j["id"]: j.get("status", "scheduled") for j in self.job_rows.values()},
            "fees": self.fees,
        }


def build(config: dict, clock):
    world = World(config, clock)
    flow = DispatchAndSchedule(world, world, world, world, world, world, world, world)
    return WORKFLOW, flow.handlers(), flow.context, world


def seeded_day(seed: int, techs: int = 6, jobs: int = 24) -> tuple[list[dict], list[dict]]:
    """A reproducible busy day: the same seed always gives the same technicians and jobs."""
    rng = random.Random(seed)
    day = datetime(2027, 1, 5, 8, tzinfo=timezone.utc)
    zones = ["north", "south", "east"]
    crew = [
        {
            "id": f"t{i:02d}",
            "name": f"Tech {i}",
            "skills": ["hvac", "plumbing"] if i % 2 == 0 else ["hvac"],
            "licenses": ["gas"] if i % 3 == 0 else [],
            "zones": zones[:2] + ([zones[2]] if i % 2 == 0 else []),
            "zone": zones[i % 3],
            "level": ["lead", "tech", "tech", "trainee"][i % 4],
            "supervisor": "t00" if i % 4 == 3 else "",
            "on_shift": True,
            "shift_end": (day + timedelta(hours=10)).isoformat(),
            "jobs": [],
            "gps": {"zone": zones[i % 3], "confidence": 0.9, "age_seconds": 30},
        }
        for i in range(techs)
    ]
    work = []
    for n in range(jobs):
        start = day + timedelta(minutes=30 * rng.randrange(0, 16))
        work.append(
            {
                "id": f"j{n:03d}",
                "service": rng.choice(["tune_up", "furnace_repair", "drain_cleaning"]),
                "skill": rng.choice(["hvac", "plumbing", "hvac"]),
                "license": "",
                "zone": rng.choice(zones),
                "start": start.isoformat(),
                "end": (start + timedelta(minutes=rng.choice([60, 90, 120]))).isoformat(),
                "priority": rng.choice(["P1", "P2", "P3", "P3", "P4"]),
                "trainee_ok": rng.random() < 0.3,
            }
        )
    return crew, work
