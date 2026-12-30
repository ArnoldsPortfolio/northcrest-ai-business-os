"""dispatch_and_schedule (W3): who goes to which job, ETA and late notices, call-outs, overruns, and the end-of-day check.

`route` picks the path from `kind` (dispatch, decline, call_out, truck_breakdown, overrun, customer_not_home, late, reconcile) and skips the steps that
do not apply. Only a whitelisted P3/P4 job with a clean top candidate is assigned without a person; everything else gets a ranked list in front of a
dispatcher. Scoring is deterministic (see scoring.py). Text goes only through ConsentedTexts.
"""

from datetime import datetime, timedelta

from northcrest_workflows.book_and_triage.rules import AUTO_WHITELIST
from northcrest_workflows.dispatch_and_schedule import scoring, templates
from northcrest_workflows.engine import Retry, Step, StepContext, Workflow
from northcrest_workflows.lead_response.ports import ConsentedTexts

KEY = "dispatch_and_schedule"
LADDER = ("admin", "owner")
DAY = 86400
SURGE_RATIO = 3
LATE_GRACE_MINUTES = 15
NOT_HOME_WAIT = 900


def _human(key: str, role: str, title: str, sla: float = 3600) -> Step:
    return Step(key, "human_only", "", role=role, escalate_to=LADDER, timeout_seconds=sla, title=title)


def _gate(key: str, kind: str) -> Step:
    return Step(key, "approval_gate", kind, timeout_seconds=2 * DAY)


STEPS = (
    Step("route", "auto", "dp.route", retry=Retry(2)),
    Step("score", "auto", "dp.score"),
    _gate("surge_gate", "surge_deferral"),
    Step("defer_apply", "auto", "dp.defer_apply"),
    _gate("displace_gate", "emergency_displacement"),
    Step("displace_apply", "auto", "dp.displace_apply"),
    _gate("overtime_gate", "overtime_assignment"),
    _human("assign_task", "dispatcher", "Pick a technician from the ranked list", 900),
    Step("assign", "auto", "dp.assign", compensate="dp.unassign"),
    Step("eta_notice", "notify", "dp.eta_notice"),
    Step("callout_propose", "auto", "dp.callout_propose"),
    _gate("callout_gate", "bulk_reassignment"),
    Step("callout_apply", "auto", "dp.callout_apply"),
    _human("callout_task", "dispatcher", "Some jobs could not be placed: handle by hand", 1800),
    Step("overrun_plan", "auto", "dp.overrun_plan"),
    _gate("overrun_gate", "bulk_reassignment"),
    Step("overrun_apply", "auto", "dp.overrun_apply"),
    Step("not_home_notice", "notify", "dp.not_home_notice"),
    Step("not_home_wait", "wait", timeout_seconds=NOT_HOME_WAIT),
    Step("not_home_check", "auto", "dp.not_home_check"),
    _gate("trip_fee_gate", "trip_fee"),
    Step("trip_fee_apply", "auto", "dp.trip_fee_apply"),
    Step("late_notice", "notify", "dp.late_notice"),
    _human("late_task", "dispatcher", "Technician is late: keep, or reassign", 900),
    Step("eod_reconcile", "auto", "dp.eod_reconcile"),
    _human("eod_task", "dispatcher", "End of day: fix the open items", 4 * 3600),
    Step("finish", "auto", "dp.finish"),
)
WORKFLOW = Workflow(KEY, "dispatch.requested", STEPS)
_ALL = tuple(step.key for step in STEPS)
_ALWAYS = {"route", "finish"}
_PATHS = {
    "dispatch": {"score", "surge_gate", "defer_apply", "displace_gate", "displace_apply", "overtime_gate", "assign_task", "assign", "eta_notice"},
    "callout": {"callout_propose", "callout_gate", "callout_apply", "callout_task"},
    "overrun": {"overrun_plan", "overrun_gate", "overrun_apply"},
    "not_home": {"not_home_notice", "not_home_wait", "not_home_check", "trip_fee_gate", "trip_fee_apply"},
    "late": {"late_notice", "late_task"},
    "reconcile": {"eod_reconcile", "eod_task"},
}
_KIND_PATH = {
    "call_out": "callout",
    "truck_breakdown": "callout",
    "overrun": "overrun",
    "customer_not_home": "not_home",
    "late": "late",
    "reconcile": "reconcile",
}
_PICK = ("assign_task", "displace_gate", "displace_apply", "overtime_gate")


def _t(value) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


class DispatchAndSchedule:
    def __init__(self, board, roster, prices, consent, texts, pager, clock, events) -> None:
        self.p = {"board": board, "roster": roster, "prices": prices, "pager": pager, "clock": clock, "events": events}
        self._sender = ConsentedTexts(consent, texts)

    def handlers(self) -> dict:
        names = (
            "route score defer_apply displace_apply assign unassign eta_notice callout_propose callout_apply overrun_plan overrun_apply not_home_notice "
            "not_home_check trip_fee_apply late_notice eod_reconcile finish"
        ).split()
        return {f"dp.{name}": getattr(self, f"_{name}") for name in names}

    def context(self, run: dict) -> dict:
        """What the dispatcher sees on a task: the job, the ranked candidates with reasons, and what the system already did."""
        pay, out = run.get("payload") or {}, run.get("outputs") or {}
        score = out.get("score", {})
        return {
            "job_id": pay.get("job_id", ""),
            "kind": pay.get("kind", "dispatch"),
            "ranked": score.get("ranked", []),
            "rejected": score.get("rejected", {}),
            "surge": score.get("surge", False),
            "proposal": pay.get("proposal"),
        }

    # --- sweepers the worker runs on a timer; each starts an idempotent run ----------------------------------------------------

    def detect_lateness(self, engine) -> int:
        """Any assigned job whose start passed by the grace period with no check-in starts a `late` run; the trigger key makes it one run per job."""
        now, started = self.p["clock"].now(), 0
        for job in self.p["board"].assigned_jobs():
            if now > _t(job["start"]) + timedelta(minutes=LATE_GRACE_MINUTES) and not job.get("checked_in"):
                engine.start(KEY, f"late:{job['id']}", {"kind": "late", "job_id": job["id"]})
                started += 1
        return started

    def end_of_day(self, engine, day: str) -> dict:
        return engine.start(KEY, f"eod:{day}", {"kind": "reconcile", "day": day})

    # --- helpers ---------------------------------------------------------------------------------------------------------------

    def _out(self, ctx: StepContext, key: str) -> dict:
        return (ctx.outputs or {}).get(key, {})

    def _skip(self, path: str, extra: set[str]) -> list[str]:
        keep = _PATHS.get(path, set()) | _ALWAYS | extra
        return [key for key in _ALL if key not in keep]

    def _text(self, ctx: StepContext, job_id: str, body: str, tag: str) -> dict:
        who = self.p["board"].customer(job_id)
        result = self._sender.send(who.get("phone", ""), body, f"{ctx.idem_key}:{tag}:{job_id}")
        return {"sent": bool(result.get("sent")), "reason": result.get("reason", "")}

    def _techs(self, ctx: StepContext) -> list[dict]:
        return self.p["roster"].techs(ctx.payload.get("day", ""))

    # --- steps -----------------------------------------------------------------------------------------------------------------

    def _route(self, ctx: StepContext) -> dict:
        kind = ctx.payload.get("kind", "dispatch")
        path = _KIND_PATH.get(kind, "dispatch")
        extra: dict = {}
        if kind == "decline":
            tech = ctx.payload.get("tech_id", "")
            self.p["board"].unassign(ctx.payload["job_id"], ctx.idem_key)
            self.p["events"].emit("tech_declined", {"job_id": ctx.payload["job_id"], "tech_id": tech})
            extra = {"_payload": {"exclude": [*ctx.payload.get("exclude", []), tech]}}
        return {"path": path, "kind": kind, "_skip": self._skip(path, set()), **extra}

    def _score(self, ctx: StepContext) -> dict:
        board, job = self.p["board"], self.p["board"].job(ctx.payload["job_id"])
        techs = self._techs(ctx)
        ranked, rejected = scoring.rank(job, techs, self.p["roster"].matrix(), ctx.payload.get("exclude", []))
        free = [t for t in techs if t.get("on_shift") and not t.get("off")]
        surge = len(board.open_jobs(ctx.payload.get("day", ""))) >= SURGE_RATIO * max(len(free), 1)
        out = {"ranked": ranked[:5], "rejected": rejected, "surge": surge, "priority": job["priority"]}
        if surge and job["priority"] in ("P3", "P4"):
            return {**out, "mode": "defer", "_skip": list(_PICK) + ["assign", "eta_notice"]}
        keep = self._pick_path(job, ranked, techs)
        skip = [k for k in (*_PICK, "surge_gate", "defer_apply") if k not in keep]
        if keep == {"displace_gate", "displace_apply"}:
            move = scoring.displacement(job, techs, self.p["roster"].matrix())
            return {**out, "mode": "displace", "displacement": move, "_skip": skip, "_payload": {"displacement": move}}
        return {**out, "mode": "auto" if not keep else "manual", "_skip": skip}

    @staticmethod
    def _pick_path(job: dict, ranked: list[dict], techs: list[dict]) -> set[str]:
        """Which of the human or gate steps stay on: none (auto), the overtime gate, displacement, or a dispatcher's pick."""
        if not ranked:
            displace = scoring.displacement(job, techs) if job["priority"] == "P1" else None
            return {"displace_gate", "displace_apply"} if displace else {"assign_task"}
        top = ranked[0]
        clean = job.get("service") in AUTO_WHITELIST and job["priority"] in ("P3", "P4") and not top["low_gps"] and not job.get("flags")
        if not clean:
            return {"assign_task"}
        return {"overtime_gate"} if top["overtime"] else set()

    def _defer_apply(self, ctx: StepContext) -> dict:
        job_id = ctx.payload["job_id"]
        self.p["board"].defer(job_id, ctx.idem_key)
        self.p["events"].emit("job_deferred", {"job_id": job_id, "reason": "surge"})
        return {"deferred": True, **self._text(ctx, job_id, templates.fill(templates.MOVED, self.p["board"].customer(job_id).get("name", "")), "defer")}

    def _displace_apply(self, ctx: StepContext) -> dict:
        move = self._out(ctx, "score")["displacement"]
        board = self.p["board"]
        for other in move["displaced"]:
            board.unassign(other, ctx.idem_key)
            self._text(ctx, other, templates.fill(templates.MOVED, board.customer(other).get("name", "")), "displaced")
            self.p["events"].emit("job_displaced", {"job_id": other, "for": ctx.payload["job_id"]})
        return {"tech_id": move["tech_id"], "displaced": move["displaced"]}

    def _chosen(self, ctx: StepContext) -> tuple[str, list[str]]:
        """The technician (and supervisor to pair with) that this run assigns."""
        displaced = self._out(ctx, "displace_apply")
        human = self._out(ctx, "assign_task")
        if displaced.get("tech_id"):
            return displaced["tech_id"], []
        if human and not human.get("skipped"):
            tech = self.p["board"].assigned_tech(ctx.payload["job_id"])
            return tech or "", []
        ranked = self._out(ctx, "score").get("ranked", [])
        return (ranked[0]["tech_id"], [ranked[0]["pair_with"]] if ranked[0]["pair_with"] else []) if ranked else ("", [])

    def _assign(self, ctx: StepContext) -> dict:
        tech, pair = self._chosen(ctx)
        if not tech:
            self.p["events"].emit("dispatch_unassigned", {"job_id": ctx.payload["job_id"]})
            return {"assigned": False, "_skip": ["eta_notice"]}
        self.p["board"].assign(ctx.payload["job_id"], [tech, *pair], ctx.idem_key)
        self.p["events"].emit("job_dispatched", {"job_id": ctx.payload["job_id"], "tech_id": tech, "pair": pair})
        return {"assigned": True, "tech_id": tech, "pair": pair}

    def _unassign(self, ctx: StepContext) -> dict:
        self.p["board"].unassign(ctx.payload["job_id"], ctx.idem_key)
        return {"unassigned": True}

    def _eta_notice(self, ctx: StepContext) -> dict:
        job = self.p["board"].job(ctx.payload["job_id"])
        tech = next(t for t in self._techs(ctx) if t["id"] == self._out(ctx, "assign")["tech_id"])
        low = scoring.low_gps(tech)
        where = (tech.get("gps") or {}).get("zone") or tech.get("zone", "")
        eta = max(self.p["clock"].now() + timedelta(minutes=scoring.drive_minutes(where, job["zone"], self.p["roster"].matrix())), _t(job["start"]))
        spread = timedelta(minutes=60 if low else 15)
        window = f"{(eta - spread).strftime('%I:%M %p')} to {(eta + spread).strftime('%I:%M %p')}"
        who = self.p["board"].customer(job["id"])
        sent = self._text(ctx, job["id"], templates.fill(templates.ETA, who.get("name", ""), tech.get("name", ""), window), "eta")
        self.p["events"].emit("eta_sent", {"job_id": job["id"], "low_confidence": low, "sent": sent["sent"]})
        return {**sent, "window": window, "low_confidence": low}

    def _callout_propose(self, ctx: StepContext) -> dict:
        tech_id, day = ctx.payload["tech_id"], ctx.payload.get("day", "")
        jobs = [self.p["board"].job(j["id"]) for j in self.p["board"].jobs_for(tech_id, day)]
        others = [t for t in self._techs(ctx) if t["id"] != tech_id]
        proposal = scoring.plan(jobs, others, self.p["roster"].matrix())
        proposal["reason"] = ctx.payload["kind"]
        proposal["from"] = tech_id
        return {"proposal": proposal, "_payload": {"proposal": proposal}, "_skip": [] if proposal["unplaced"] else ["callout_task"]}

    def _callout_apply(self, ctx: StepContext) -> dict:
        proposal = ctx.payload["proposal"]
        for job_id, tech in proposal["placed"].items():
            self.p["board"].assign(job_id, [tech], ctx.idem_key)
        self.p["events"].emit("bulk_reassigned", {"count": len(proposal["placed"]), "reason": proposal["reason"], "unplaced": len(proposal["unplaced"])})
        return {"moved": len(proposal["placed"]), "unplaced": proposal["unplaced"]}

    def _overrun_plan(self, ctx: StepContext) -> dict:
        tech_id, over = ctx.payload["tech_id"], int(ctx.payload.get("minutes_over") or 0)
        after = [
            j for j in self.p["board"].jobs_for(tech_id, ctx.payload.get("day", "")) if _t(j["start"]) >= _t(self.p["board"].job(ctx.payload["job_id"])["end"])
        ]
        late = [self.p["board"].job(j["id"]) for j in after if over > LATE_GRACE_MINUTES]
        others = [t for t in self._techs(ctx) if t["id"] != tech_id]
        proposal = scoring.plan(late, others, self.p["roster"].matrix()) if late else {"placed": {}, "unplaced": []}
        proposal.update({"reason": "overrun", "from": tech_id, "late": [j["id"] for j in late]})
        return {"proposal": proposal, "_payload": {"proposal": proposal}, "_skip": [] if proposal["placed"] else ["overrun_gate"]}

    def _overrun_apply(self, ctx: StepContext) -> dict:
        proposal = ctx.payload["proposal"]
        for job_id, tech in proposal["placed"].items():
            self.p["board"].assign(job_id, [tech], ctx.idem_key)
        stay = [j for j in proposal["late"] if j not in proposal["placed"]]
        sent = [self._text(ctx, j, templates.fill(templates.LATE, self.p["board"].customer(j).get("name", "")), "overrun")["sent"] for j in stay]
        self.p["events"].emit("overrun_handled", {"moved": len(proposal["placed"]), "notified": sum(sent)})
        return {"moved": len(proposal["placed"]), "notified": sum(sent)}

    def _not_home_notice(self, ctx: StepContext) -> dict:
        job_id = ctx.payload["job_id"]
        self.p["events"].emit("customer_not_home", {"job_id": job_id})
        return self._text(ctx, job_id, templates.fill(templates.NOT_HOME, self.p["board"].customer(job_id).get("name", "")), "not_home")

    def _not_home_check(self, ctx: StepContext) -> dict:
        job_id = ctx.payload["job_id"]
        if ctx.payload.get("customer_reached"):
            return {"requeued": False, "_skip": ["trip_fee_gate", "trip_fee_apply"]}
        self.p["board"].unassign(job_id, ctx.idem_key)
        self.p["events"].emit("job_requeued", {"job_id": job_id, "reason": "customer_not_home"})
        return {"requeued": True, "_skip": [] if ctx.payload.get("fee_requested") else ["trip_fee_gate", "trip_fee_apply"]}

    def _trip_fee_apply(self, ctx: StepContext) -> dict:
        amount = self.p["prices"].fee("trip")
        self.p["board"].apply_fee(ctx.payload["job_id"], amount, ctx.idem_key)
        self.p["events"].emit("trip_fee_applied", {"job_id": ctx.payload["job_id"], "amount": amount})
        return {"amount": amount}

    def _late_notice(self, ctx: StepContext) -> dict:
        job_id = ctx.payload["job_id"]
        self.p["events"].emit("lateness_detected", {"job_id": job_id})
        return self._text(ctx, job_id, templates.fill(templates.LATE, self.p["board"].customer(job_id).get("name", "")), "late")

    def _eod_reconcile(self, ctx: StepContext) -> dict:
        jobs = self.p["board"].jobs_day(ctx.payload["day"])
        now = self.p["clock"].now()
        unassigned = [j["id"] for j in jobs if not j.get("tech") and j["status"] != "done"]
        unfinished = [j["id"] for j in jobs if j.get("tech") and j["status"] != "done" and _t(j["end"]) < now]
        clash = self._double_booked(jobs)
        found = {"done": sum(j["status"] == "done" for j in jobs), "unassigned": unassigned, "unfinished": unfinished, "double_booked": clash}
        self.p["events"].emit("eod_reconciled", {"day": ctx.payload["day"], **{k: (len(v) if isinstance(v, list) else v) for k, v in found.items()}})
        return {**found, "_skip": [] if unassigned or unfinished or clash else ["eod_task"]}

    @staticmethod
    def _double_booked(jobs: list[dict]) -> list[str]:
        bad, by_tech = [], {}
        for job in jobs:
            by_tech.setdefault(job.get("tech"), []).append(job)
        for tech, items in by_tech.items():
            for i, a in enumerate(items):
                for b in items[i + 1 :]:
                    if tech and scoring.overlaps(a, b):
                        bad += [a["id"], b["id"]]
        return sorted(set(bad))

    def _finish(self, ctx: StepContext) -> dict:
        path = self._out(ctx, "route").get("path", "")
        self.p["events"].emit("dispatch_finished", {"run_id": ctx.run_id, "path": path})
        return {"path": path}
