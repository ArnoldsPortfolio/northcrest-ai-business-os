"""book_and_triage (W2): from an inbound request to a held, confirmed, reminded appointment.

`triage` picks the path (book, incomplete, cancel, batch) and skips steps that do not apply; `propose_slots` then skips the money and scope gates
the chosen slot does not need. Only P3 and P4 whitelisted jobs with no flags book without a person. Text goes only through ConsentedTexts.
A slot is held through the calendar port, which is one database transaction against the no-overlap constraint, so two bookings never share it.
"""

from datetime import datetime, timedelta

from northcrest_workflows.book_and_triage import rules, templates
from northcrest_workflows.book_and_triage.dto import reschedule_proposal
from northcrest_workflows.engine import Retry, Step, StepContext, Workflow
from northcrest_workflows.lead_response.ports import ConsentedTexts
from northcrest_workflows.lead_response.rules import emergency_reason
from northcrest_workflows.lead_response.workflow import address_key

KEY = "book_and_triage"
LADDER = ("admin", "owner")
REQUIRED = ("name", "phone", "address", "service")
DAY = 86400


def _human(key: str, role: str, title: str, sla: float = 3600, ladder: tuple[str, ...] = LADDER) -> Step:
    return Step(key, "human_only", "", role=role, escalate_to=ladder, timeout_seconds=sla, title=title)


def _gate(key: str, kind: str) -> Step:
    return Step(key, "approval_gate", kind, timeout_seconds=2 * DAY)


STEPS = (
    Step("intake", "auto", "bt.intake", retry=Retry(2)),
    Step("triage", "auto", "bt.triage"),
    _human("incomplete_task", "dispatcher", "Intake is missing details: call the customer"),
    _gate("cancel_fee_gate", "late_cancel_fee"),
    Step("apply_cancel_fee", "auto", "bt.apply_cancel_fee"),
    Step("batch_propose", "auto", "bt.batch_propose"),
    _gate("batch_gate", "reschedule_batch"),
    Step("batch_apply", "auto", "bt.batch_apply"),
    Step("page_oncall", "notify", "bt.page_oncall"),
    _human("hazard_task", "dispatcher", "SAFETY: call the customer now", 300),
    _human("minor_task", "admin", "Only a minor will be on site: confirm an adult", 4 * 3600, ("owner",)),
    _human("access_task", "dispatcher", "Get gate or access notes before dispatch", 4 * 3600),
    Step("payer_record", "auto", "bt.payer_record"),
    Step("qualify", "auto", "bt.qualify"),
    _human("routing_task", "dispatcher", "No qualified technician: route by hand", 3600),
    Step("propose_slots", "auto", "bt.propose_slots"),
    _gate("surcharge_gate", "after_hours_surcharge"),
    _gate("bump_gate", "same_day_bump"),
    _gate("fee_gate", "fee_override"),
    _gate("scope_gate", "commercial_booking"),
    _gate("permit_gate", "permit_job"),
    _gate("booking_gate", "booking_review"),
    Step("hold", "auto", "bt.hold", compensate="bt.release_hold"),
    _human("no_slot_task", "dispatcher", "Every offered slot was taken: offer new times", 3600),
    Step("confirm_wait", "wait", timeout_seconds=rules.HOLD_SECONDS),
    Step("confirm", "auto", "bt.confirm"),
    _human("release_task", "dispatcher", "Customer did not confirm; slot released: follow up", 4 * 3600),
    Step("send_confirmation", "notify", "bt.send_confirmation"),
    Step("schedule_reminders", "auto", "bt.schedule_reminders"),
    Step("recheck_wait", "wait", timeout_seconds=3600),
    Step("recheck", "auto", "bt.recheck"),
    Step("post_page", "notify", "bt.post_page"),
    _human("post_task", "dispatcher", "SAFETY after booking: call the customer now", 300),
    Step("finish", "auto", "bt.finish"),
)
WORKFLOW = Workflow(KEY, "booking.requested", STEPS)
_ALL = tuple(step.key for step in STEPS)
_ALWAYS = {"intake", "triage", "finish"}
_AFTER_BOOKING_KEEP = ("send_confirmation", "schedule_reminders", "recheck_wait", "recheck")
_LATER = (
    "surcharge_gate",
    "bump_gate",
    "fee_gate",
    "scope_gate",
    "permit_gate",
    "booking_gate",
    "routing_task",
    "no_slot_task",
    "release_task",
    "post_page",
    "post_task",
)
_KEEP = {
    "incomplete": {"incomplete_task"},
    "cancel": {"cancel_fee_gate", "apply_cancel_fee"},
    "batch": {"batch_propose", "batch_gate", "batch_apply"},
    "book": {"payer_record", "qualify", "propose_slots", "hold", "confirm_wait", "confirm", *_AFTER_BOOKING_KEEP, *_LATER},
}
_AFTER_BOOKING = ("send_confirmation", "schedule_reminders", "recheck_wait", "recheck", "post_page", "post_task")
_GATES = ("surcharge_gate", "bump_gate", "fee_gate", "scope_gate", "permit_gate", "booking_gate")
_REVIEW = {"needs_review_priority", "not_whitelisted", "authorization_needed", "minor_on_site", "specific_tech"}


def _when(slot: dict) -> str:
    return datetime.fromisoformat(slot["start"].replace("Z", "+00:00")).strftime("%a %b %d at %I:%M %p")


def _iso(value: str) -> datetime:
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


class BookAndTriage:
    def __init__(self, calendar, techs, prices, consent, texts, pager, clock, events, payers, reminders) -> None:
        self.p = {"cal": calendar, "techs": techs, "prices": prices, "pager": pager, "clock": clock, "events": events, "payers": payers, "rem": reminders}
        self._consent, self._sender = consent, ConsentedTexts(consent, texts)

    def handlers(self) -> dict:
        names = (
            "intake triage apply_cancel_fee batch_propose batch_apply page_oncall payer_record qualify propose_slots hold release_hold confirm "
            "send_confirmation schedule_reminders recheck post_page finish"
        ).split()
        return {f"bt.{name}": getattr(self, f"_{name}") for name in names}

    def context(self, run: dict) -> dict:
        pay, out = run.get("payload") or {}, run.get("outputs") or {}
        triage = out.get("triage", {})
        return {
            "customer": {"name": pay.get("name", ""), "phone": pay.get("phone", ""), "address": pay.get("address", "")},
            "message": pay.get("message", ""),
            "triage": {k: triage.get(k) for k in ("priority", "flags", "path")},
            "slot": (out.get("propose_slots") or {}).get("slot"),
            "access_notes": pay.get("access_notes", ""),
        }

    def send_due_reminders(self) -> int:
        """Sweeper the worker runs each minute: sends reminders that are due, skipping any whose visit was cancelled or moved."""
        sent = 0
        for item in self.p["rem"].due(self.p["clock"].now()):
            live = self.p["cal"].is_booked(item["slot_id"], item["run_id"])
            result = self._sender.send(item["phone"], item["body"], f"{item['run_id']}:{item['kind']}") if live else {"sent": False}
            self.p["rem"].mark(item["id"], bool(result.get("sent")))
            sent += bool(result.get("sent"))
        return sent

    # --- helpers ---------------------------------------------------------------------------------------------------------------

    def _out(self, ctx: StepContext, key: str) -> dict:
        return (ctx.outputs or {}).get(key, {})

    def _skip(self, path: str, extra: set[str]) -> list[str]:
        keep = _KEEP.get(path, set()) | extra | _ALWAYS
        return [key for key in _ALL if key not in keep]

    # --- steps -----------------------------------------------------------------------------------------------------------------

    def _intake(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        missing = [f for f in REQUIRED if not str(pay.get(f) or "").strip()] if pay.get("kind", "book") == "book" else []
        phone = "".join(ch for ch in str(pay.get("phone") or "") if ch.isdigit())
        return {"missing": missing, "phone": phone, "address_key": address_key(pay.get("address", "")), "_payload": {"phone": phone}}

    def _triage(self, ctx: StepContext) -> dict:
        pay, kind = ctx.payload, ctx.payload.get("kind", "book")
        if kind in ("no_show", "late_cancel"):
            return {"path": "cancel", "flags": [], "priority": "", "_skip": self._skip("cancel", set())}
        if kind == "reschedule_batch":
            return {"path": "batch", "flags": [], "priority": "", "_skip": self._skip("batch", set())}
        if self._out(ctx, "intake").get("missing"):
            return {"path": "incomplete", "flags": [], "priority": "", "_skip": self._skip("incomplete", set())}
        text = str(pay.get("message") or "")
        prio = rules.priority(pay["service"], text)
        flags = rules.flags(pay, prio)
        extra = self._extras(pay, prio, flags)
        return {"path": "book", "priority": prio, "flags": flags, "skill": rules.skill_for(pay["service"]), "_skip": self._skip("book", extra)}

    @staticmethod
    def _extras(pay: dict, prio: str, flags: list[str]) -> set[str]:
        extra: set[str] = set()
        if prio == "P1":
            extra |= {"page_oncall", "hazard_task"}
        if "minor_on_site" in flags:
            extra.add("minor_task")
        if rules.needs_access_notes(pay):
            extra.add("access_task")
        return extra

    def _apply_cancel_fee(self, ctx: StepContext) -> dict:
        amount = self.p["prices"].fee(ctx.payload.get("kind", "late_cancel"))
        self.p["cal"].apply_fee(ctx.payload.get("job_id", ""), amount, ctx.idem_key)
        self.p["events"].emit("cancel_fee_applied", {"job_id": ctx.payload.get("job_id", ""), "amount": amount})
        return {"amount": amount}

    def _batch_propose(self, ctx: StepContext) -> dict:
        proposal = reschedule_proposal(list(ctx.payload.get("items") or []))
        return {"proposal": proposal, "_payload": {"proposal": proposal}}

    def _batch_apply(self, ctx: StepContext) -> dict:
        moves = ctx.payload.get("proposal", {}).get("moves", [])
        for move in moves:
            self.p["cal"].move(move["job_id"], move["to"], ctx.idem_key)
        self.p["events"].emit("reschedule_batch_applied", {"count": len(moves)})
        return {"moved": len(moves)}

    def _page_oncall(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        self.p["pager"].page(
            {
                "reason": "safety hazard",
                "customer": pay.get("name", ""),
                "phone": pay.get("phone", ""),
                "address": pay.get("address", ""),
                "message": pay.get("message", ""),
            }
        )
        self.p["events"].emit("emergency_paged", {"run_id": ctx.run_id})
        return {"paged": True}

    def _payer_record(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        if pay.get("requester_role") not in ("tenant", "landlord", "property_manager"):
            return {"recorded": False}
        payer = pay.get("payer") or {}
        authorized = bool(payer.get("authorized"))
        record = {
            "requester": pay.get("name", ""),
            "role": pay.get("requester_role"),
            "payer": payer,
            "address": pay.get("address", ""),
            "authorized": authorized,
        }
        self.p["payers"].record(record)
        return {"recorded": True, "authorized": authorized}

    def _qualify(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        zone = self.p["techs"].zone(pay.get("postal_code", ""))
        found = self.p["techs"].qualified(rules.skill_for(pay["service"]), rules.license_for(pay["service"]), zone, pay.get("equipment", ""))
        if not found:
            self.p["events"].emit("no_qualified_tech", {"service": pay["service"], "equipment": pay.get("equipment", "")})
            skip = [k for k in _ALL if k not in {"routing_task", "finish", "intake", "triage"} and not self._finished(ctx, k)]
            return {"techs": [], "zone": zone, "_skip": skip}
        return {"techs": [t["id"] for t in found], "zone": zone, "_skip": ["routing_task"]}

    def _finished(self, ctx: StepContext, key: str) -> bool:
        return key in (ctx.outputs or {})

    def _propose_slots(self, ctx: StepContext) -> dict:
        pay, techs = ctx.payload, self._out(ctx, "qualify")["techs"]
        want = pay.get("preferred_tech")
        pool = [want] if want in techs else techs
        slots = self.p["cal"].offer(pool, int(pay.get("limit") or 3))
        if not slots and want:
            slots = self.p["cal"].offer(techs, 3)
        triage = self._out(ctx, "triage")
        need = self._gates_needed(pay, triage, slots[0]) if slots else set()
        if not slots:
            self.p["events"].emit("slot_conflict", {"run_id": ctx.run_id})
            return {"slots": [], "slot": None, "gates": [], "_skip": [*_GATES, "hold", "confirm_wait", "confirm", "release_task", *_AFTER_BOOKING]}
        skip = [g for g in _GATES if g not in need]
        return {
            "slots": slots,
            "slot": slots[0] if slots else None,
            "gates": sorted(need),
            "_skip": skip,
            "_payload": {"slot_id": slots[0]["id"] if slots else ""},
        }

    def _gates_needed(self, pay: dict, triage: dict, slot: dict) -> set[str]:
        flags, need = set(triage.get("flags", [])), set()
        clock = self.p["clock"]
        if not clock.is_open(_iso(slot["start"])) or slot.get("overtime"):
            need.add("surcharge_gate")
        if slot.get("bumps"):
            need.add("bump_gate")
        if self._fee_differs(pay):
            need.add("fee_gate")
        if flags & {"commercial", "multi_unit"}:
            need.add("scope_gate")
        if "permit" in flags:
            need.add("permit_gate")
        if flags & _REVIEW:
            need.add("booking_gate")
        return need

    def _fee_differs(self, pay: dict) -> bool:
        return any(pay.get("fees", {}).get(kind) is not None and pay["fees"][kind] != self.p["prices"].fee(kind) for kind in ("trip", "diagnostic"))

    def _hold(self, ctx: StepContext) -> dict:
        expires = self.p["clock"].now() + timedelta(seconds=rules.HOLD_SECONDS)
        for slot in self._out(ctx, "propose_slots").get("slots", []):
            if self.p["cal"].hold(slot["id"], ctx.run_id, expires):
                kept = {"slot": slot, "expires_at": expires.isoformat(), "confirmed": bool(ctx.payload.get("confirmed"))}
                return {
                    **kept,
                    "_skip": ["no_slot_task"] + (["confirm_wait", "release_task"] if kept["confirmed"] else []),
                    "_payload": {"slot_id": slot["id"]},
                }
        self.p["events"].emit("slot_conflict", {"run_id": ctx.run_id})
        rest = [
            k
            for k in ("confirm_wait", "confirm", "release_task", "send_confirmation", "schedule_reminders", "recheck_wait", "recheck", "post_page", "post_task")
        ]
        return {"slot": None, "_skip": rest}

    def _release_hold(self, ctx: StepContext) -> dict:
        slot = self._out(ctx, "hold").get("slot")
        if slot:
            self.p["cal"].release(slot["id"], ctx.run_id)
        return {"released": bool(slot)}

    def _confirm(self, ctx: StepContext) -> dict:
        held = self._out(ctx, "hold")
        if held.get("confirmed") or ctx.payload.get("confirmed"):
            self.p["cal"].book(held["slot"]["id"], ctx.run_id)
            self.p["events"].emit("lead_booked", {"lead_id": ctx.payload.get("lead_id", ""), "run_id": ctx.run_id})
            return {"booked": True, "_skip": ["release_task"]}
        reason = "unreachable" if int(ctx.payload.get("attempts_made") or 0) >= rules.MAX_ATTEMPTS else "no_answer"
        self.p["cal"].release(held["slot"]["id"], ctx.run_id)
        self.p["events"].emit("slot_released", {"run_id": ctx.run_id, "reason": reason})
        self._send(ctx, templates.fill(templates.RELEASED, ctx.payload.get("name", "")), "released")
        return {"booked": False, "reason": reason, "_skip": list(_AFTER_BOOKING)}

    def _send(self, ctx: StepContext, body: str, tag: str) -> dict:
        result = self._sender.send(str(ctx.payload.get("phone") or ""), body, f"{ctx.idem_key}:{tag}")
        return {"sent": bool(result.get("sent")), "reason": result.get("reason", "")}

    def _send_confirmation(self, ctx: StepContext) -> dict:
        slot = self._out(ctx, "hold")["slot"]
        prep = rules.PREP.get(ctx.payload["service"], rules.PREP["default"])
        return self._send(ctx, templates.fill(templates.CONFIRM, ctx.payload.get("name", ""), _when(slot), prep), "confirm")

    def _schedule_reminders(self, ctx: StepContext) -> dict:
        slot, now = self._out(ctx, "hold")["slot"], self.p["clock"].now()
        start, made = _iso(slot["start"]), []
        for kind, hours, template in (("48h", 48, templates.REMIND_48), ("2h", 2, templates.REMIND_2)):
            at = start - timedelta(hours=hours)
            if at > now:
                body = templates.fill(template, ctx.payload.get("name", ""), _when(slot))
                self.p["rem"].schedule(
                    {"run_id": ctx.run_id, "slot_id": slot["id"], "at": at, "kind": kind, "phone": str(ctx.payload.get("phone")), "body": body}
                )
                made.append(kind)
        return {"scheduled": made}

    def _recheck(self, ctx: StepContext) -> dict:
        """A hazard mentioned after booking becomes P1: a person is paged and the booking is reviewed by hand."""
        why = emergency_reason(str(ctx.payload.get("update_message") or ""))
        if not why:
            return {"reclassified": False, "_skip": ["post_page", "post_task"]}
        self.p["events"].emit("reclassified_p1", {"run_id": ctx.run_id, "reason": why})
        return {"reclassified": True, "priority": "P1", "reason": why}

    def _post_page(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        self.p["pager"].page(
            {
                "reason": "safety hazard reported after booking",
                "customer": pay.get("name", ""),
                "phone": pay.get("phone", ""),
                "message": pay.get("update_message", ""),
            }
        )
        self.p["events"].emit("emergency_paged", {"run_id": ctx.run_id})
        return {"paged": True}

    def _finish(self, ctx: StepContext) -> dict:
        path = self._out(ctx, "triage").get("path", "")
        self.p["events"].emit("booking_finished", {"run_id": ctx.run_id, "path": path})
        return {"path": path}
