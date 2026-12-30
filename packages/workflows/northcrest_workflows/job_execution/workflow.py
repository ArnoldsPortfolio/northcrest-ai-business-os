"""job_execution (W4): before, during and after a visit. One run per event on a job, chosen by `kind`.

`execute` is the main path. Packet and truck-stock check, then the visit (a technician task completed from the app), then a closeout check that
blocks closing until photos, checklist, signature and safety items are in, then the customer report draft a technician confirms, the equipment
and inventory updates, and the invoicing request.

The other kinds are what happens mid-visit: hazard, decline, part unavailable, callback, larger problem, refrigerant work, duplicate equipment,
dispute, change order, permit, substitution, warranty claim and offline sync. The four human-only judgments (diagnosis, safety verdict, red tag,
code sign-off) only ever open a task.
"""

from northcrest_workflows.engine import Retry, Step, StepContext, Workflow
from northcrest_workflows.job_execution import rules
from northcrest_workflows.lead_response.ports import ConsentedTexts

KEY = "job_execution"
DAY = 86400
TECH_LADDER = ("dispatcher", "admin")
OFFICE_LADDER = ("owner",)


def _human(key: str, role: str, title: str, sla: float = 4 * 3600, ladder: tuple[str, ...] = OFFICE_LADDER) -> Step:
    return Step(key, "human_only", "", role=role, escalate_to=ladder, timeout_seconds=sla, title=title)


def _gate(key: str, kind: str) -> Step:
    return Step(key, "approval_gate", kind, timeout_seconds=2 * DAY)


def _auto(key: str, retry: int = 2) -> Step:
    return Step(key, "auto", f"je.{key}", retry=Retry(retry))


STEPS = (
    _auto("route"),
    # execute
    _auto("packet"),
    _auto("stock_check"),
    _human("on_site", "technician", "On site: do the job in the app, then check out", 12 * 3600, TECH_LADDER),
    _auto("closeout_check"),
    _human("closeout_task", "technician", "Cannot close yet: add what is missing", 2 * 3600, TECH_LADDER),
    _auto("closeout_verify", 1),
    _auto("report_draft"),
    _human("report_confirm", "technician", "Read the customer report draft and confirm it", 4 * 3600, TECH_LADDER),
    _auto("update_equipment"),
    _auto("adjust_inventory"),
    _auto("trigger_invoicing"),
    # hazard
    _auto("hazard_report"),
    _human("hazard_task", "admin", "SAFETY: supervisor, review the reported hazard", 900),
    _auto("hazard_clear", 1),
    # declined repair
    _auto("decline_record", 1),
    _gate("decline_gate", "outbound_free_text"),
    _auto("decline_send"),
    # part unavailable
    _auto("part_options"),
    _gate("part_gate", "outbound_free_text"),
    _auto("part_send"),
    # callback
    _auto("callback_link"),
    _human("callback_task", "admin", "Callback: QA review of the original job", 24 * 3600),
    _gate("callback_gate", "callback_billing"),
    _auto("callback_apply"),
    # larger problem
    _auto("estimate_draft"),
    # refrigerant
    _auto("cert_check"),
    _human("cert_task", "admin", "No refrigerant certification on record: assign a certified tech", 3600),
    _auto("refrigerant_log", 1),
    # duplicate equipment
    _auto("merge_propose"),
    _gate("merge_gate", "equipment_merge"),
    _auto("merge_apply"),
    # dispute
    _auto("dispute_set"),
    _human("dispute_task", "admin", "Customer disputes the work: call them, no automatic messages", 3600),
    # change order
    _auto("change_check"),
    _gate("change_gate", "change_order"),
    _human("change_sign_task", "technician", "Get the customer's signature on the exact new total before working", 3600, TECH_LADDER),
    _auto("change_confirm", 1),
    # permit, substitution, warranty
    _gate("permit_gate", "permit_work"),
    _auto("permit_apply"),
    _gate("substitution_gate", "parts_substitution"),
    _auto("substitution_apply"),
    _gate("warranty_gate", "warranty_claim"),
    _auto("warranty_submit"),
    # human-only judgments
    _human("diagnosis_task", "technician", "Diagnosis is yours: record it in the app", 8 * 3600, TECH_LADDER),
    _human("verdict_task", "technician", "Safety verdict is yours (gas, CO, electrical, backflow)", 900, TECH_LADDER),
    _human("redtag_task", "technician", "Red-tagging equipment is yours", 900, TECH_LADDER),
    _human("code_task", "admin", "Code compliance sign-off is yours", 24 * 3600),
    # offline sync
    _auto("sync_apply"),
    _human("sync_task", "technician", "Offline changes conflict: pick the right value", 4 * 3600, TECH_LADDER),
    _auto("finish"),
)
WORKFLOW = Workflow(KEY, "job.event", STEPS)
_ALL = tuple(step.key for step in STEPS)
PATHS = {
    "execute": (
        "packet",
        "stock_check",
        "on_site",
        "closeout_check",
        "closeout_task",
        "closeout_verify",
        "report_draft",
        "report_confirm",
        "update_equipment",
        "adjust_inventory",
        "trigger_invoicing",
    ),
    "hazard": ("hazard_report", "hazard_task", "hazard_clear"),
    "declined": ("decline_record", "decline_gate", "decline_send"),
    "part_unavailable": ("part_options", "part_gate", "part_send"),
    "callback": ("callback_link", "callback_task", "callback_gate", "callback_apply"),
    "larger_problem": ("estimate_draft",),
    "refrigerant": ("cert_check", "cert_task", "refrigerant_log"),
    "merge_equipment": ("merge_propose", "merge_gate", "merge_apply"),
    "dispute": ("dispute_set", "dispute_task"),
    "change_order": ("change_check", "change_gate", "change_sign_task", "change_confirm"),
    "permit": ("permit_gate", "permit_apply"),
    "substitution": ("substitution_gate", "substitution_apply"),
    "warranty_claim": ("warranty_gate", "warranty_submit"),
    "diagnosis": ("diagnosis_task",),
    "safety_verdict": ("verdict_task",),
    "red_tag": ("redtag_task",),
    "code_signoff": ("code_task",),
    "sync": ("sync_apply", "sync_task"),
}
HUMAN_ONLY_KINDS = ("diagnosis", "safety_verdict", "red_tag", "code_signoff")


class JobExecution:
    def __init__(self, desk, consent, texts, pager, clock, events) -> None:
        self.p = {"desk": desk, "pager": pager, "clock": clock, "events": events}
        self._sender = ConsentedTexts(consent, texts)

    def handlers(self) -> dict:
        names = [s.key for s in STEPS if s.type in ("auto", "notify")]
        return {f"je.{name}": getattr(self, f"_{name}") for name in names}

    def context(self, run: dict) -> dict:
        pay, out = run.get("payload") or {}, run.get("outputs") or {}
        job = self.p["desk"].job(pay["job_id"]) if pay.get("job_id") else {}
        return {
            "job_id": pay.get("job_id", ""),
            "kind": pay.get("kind", "execute"),
            "customer": job.get("customer", {}),
            "missing": out.get("closeout_check", {}).get("missing", []),
            "hazard_open": bool(job.get("hazard_open")),
            "dispute": bool(job.get("dispute_flag")),
            "conflicts": pay.get("conflicts", []),
        }

    # --- helpers ---------------------------------------------------------------------------------------------------------------

    def _job(self, ctx: StepContext) -> dict:
        return self.p["desk"].job(ctx.payload["job_id"])

    def _out(self, ctx: StepContext, key: str) -> dict:
        return (ctx.outputs or {}).get(key, {})

    def _send(self, ctx: StepContext, body: str, tag: str) -> dict:
        """The only way this workflow texts a customer: not while a dispute is open, and only with consent."""
        job = self._job(ctx)
        if self.p["desk"].suppressed(job["customer"]["id"]):
            return {"sent": False, "reason": "disputed"}
        result = self._sender.send(job["customer"]["phone"], body, f"{ctx.idem_key}:{tag}")
        return {"sent": bool(result.get("sent")), "reason": result.get("reason", "")}

    def _emit(self, name: str, ctx: StepContext, **data) -> None:
        self.p["events"].emit(name, {"job_id": ctx.payload.get("job_id", ""), **data})

    # --- routing ---------------------------------------------------------------------------------------------------------------

    def _route(self, ctx: StepContext) -> dict:
        kind = ctx.payload.get("kind", "execute")
        if kind not in PATHS:
            raise ValueError(f"Unknown job event: {kind}")
        keep = set(PATHS[kind]) | {"route", "finish"}
        return {"path": kind, "_skip": [key for key in _ALL if key not in keep]}

    def _finish(self, ctx: StepContext) -> dict:
        self._emit("job_flow_finished", ctx, path=self._out(ctx, "route").get("path", ""))
        return {"path": self._out(ctx, "route").get("path", "")}

    # --- execute: before the visit ---------------------------------------------------------------------------------------------

    def _packet(self, ctx: StepContext) -> dict:
        desk, job = self.p["desk"], self._job(ctx)
        past = desk.history(job["customer"]["id"])
        packet = {
            "job_id": job["id"],
            "customer": job["customer"],
            "equipment": [{k: e.get(k) for k in ("id", "serial", "age_years", "photos")} for e in job.get("equipment", [])],
            "prior_notes": [n for h in past for n in h.get("notes", []) if not n.get("internal")],
            "likely_parts": rules.likely_parts(job.get("symptom", "")),
            "warranty": desk.warranty([e["id"] for e in job.get("equipment", [])]),
        }
        self._emit("packet_ready", ctx)
        return {**packet, "missing_parts": [], "pickup_suggestion": ""}

    def _stock_check(self, ctx: StepContext) -> dict:
        job, packet = self._job(ctx), self._out(ctx, "packet")
        stock = self.p["desk"].truck_stock(job["tech"])
        missing = [part for part in packet["likely_parts"] if stock.get(part, 0) < 1]
        suggestion = f"Pick up before arrival: {', '.join(missing)}" if missing else ""
        if missing:
            self._emit("parts_missing", ctx, parts=missing)
        return {"missing_parts": missing, "pickup_suggestion": suggestion}

    # --- execute: closing and after --------------------------------------------------------------------------------------------

    def _closeout_check(self, ctx: StepContext) -> dict:
        missing = rules.missing_for_close(self._job(ctx))
        return {"missing": missing, "_skip": [] if missing else ["closeout_task"]}

    def _closeout_verify(self, ctx: StepContext) -> dict:
        missing = rules.missing_for_close(self._job(ctx))
        if missing:
            self._emit("close_blocked", ctx, missing=missing)
            raise RuntimeError("cannot close: " + ", ".join(missing))
        self.p["desk"].set_status(ctx.payload["job_id"], "closed", ctx.idem_key)
        self._emit("job_closed", ctx)
        return {"closed": True}

    def _report_draft(self, ctx: StepContext) -> dict:
        text = rules.summarize_notes(self._job(ctx).get("notes", []))
        self.p["desk"].save_report_draft(ctx.payload["job_id"], text, ctx.idem_key)
        return {"draft": text, "confirmed_by_technician": False}

    def _update_equipment(self, ctx: StepContext) -> dict:
        job = self._job(ctx)
        for unit in job.get("equipment", []):
            self.p["desk"].update_equipment(unit["id"], {"last_service": self.p["clock"].now().date().isoformat(), "last_job": job["id"]}, ctx.idem_key)
        return {"updated": len(job.get("equipment", []))}

    def _adjust_inventory(self, ctx: StepContext) -> dict:
        used = self._job(ctx).get("parts_used", [])
        for part in used:
            self.p["desk"].inventory_adjust(part["sku"], -int(part["qty"]), f"{ctx.idem_key}:{part['sku']}")
        return {"adjusted": [p["sku"] for p in used]}

    def _trigger_invoicing(self, ctx: StepContext) -> dict:
        job = self._job(ctx)
        reason = "dispute" if job.get("dispute_flag") else ("billing_hold" if job.get("billing") == "hold" else "")
        if job.get("billing") == "no_charge":
            reason = "no_charge"
        if reason:
            self._emit("invoice_blocked", ctx, reason=reason)
            return {"requested": False, "reason": reason}
        self.p["desk"].request_invoice(job["id"], ctx.idem_key)
        self._emit("invoice_requested", ctx)
        return {"requested": True}

    # --- hazard ----------------------------------------------------------------------------------------------------------------

    def _hazard_report(self, ctx: StepContext) -> dict:
        pay, desk = ctx.payload, self.p["desk"]
        desk.safety_report(pay["job_id"], {"hazard": pay.get("hazard", ""), "details": pay.get("details", "")}, ctx.idem_key)
        desk.set_flag(pay["job_id"], "hazard_open", True)
        self.p["pager"].page({"reason": "hazard found on site", "job_id": pay["job_id"], "hazard": pay.get("hazard", "")})
        self._emit("hazard_reported", ctx, hazard=pay.get("hazard", ""))
        return {"reported": True}

    def _hazard_clear(self, ctx: StepContext) -> dict:
        job = self._job(ctx)
        how = job.get("hazard_resolution", "")
        acknowledged = how == "customer_acknowledged" and bool(job.get("signatures", {}).get("hazard_ack"))
        if how != "resolved" and not acknowledged:
            raise RuntimeError("hazard still open: resolve it or get the customer's written acknowledgement")
        self.p["desk"].set_flag(job["id"], "hazard_open", False)
        self._emit("hazard_cleared", ctx, how=how)
        return {"cleared": True, "how": how}

    # --- declined repair, unavailable part -------------------------------------------------------------------------------------

    def _decline_record(self, ctx: StepContext) -> dict:
        job, reason = self._job(ctx), str(ctx.payload.get("reason") or "").strip()
        signature = job.get("signatures", {}).get("declination")
        if not (reason and signature):
            raise ValueError("a declination needs the customer's signature and a reason")
        self.p["desk"].record_declination(job["id"], reason, signature, ctx.idem_key)
        self._emit("repair_declined", ctx, reason=reason)
        return {"recorded": True, "_skip": [] if ctx.payload.get("followup_message") else ["decline_gate", "decline_send"]}

    def _decline_send(self, ctx: StepContext) -> dict:
        return self._send(ctx, str(ctx.payload["followup_message"]), "decline")

    def _part_options(self, ctx: StepContext) -> dict:
        sku, desk = ctx.payload["sku"], self.p["desk"]
        eta, temp = desk.eta(sku), desk.temp_fix(sku)
        when = f"Expected part arrival in {eta} days." if eta is not None else "We do not have an arrival date yet."
        draft = f"We are waiting on a part ({sku}). {temp + ' ' if temp else ''}{when}"
        return {"eta_days": eta, "temporary_fix": temp, "draft": draft, "_payload": {"draft_message": draft}}

    def _part_send(self, ctx: StepContext) -> dict:
        return self._send(ctx, str(ctx.payload["draft_message"]), "part")

    # --- callback, larger problem ----------------------------------------------------------------------------------------------

    def _callback_link(self, ctx: StepContext) -> dict:
        desk, job_id = self.p["desk"], ctx.payload["job_id"]
        original = desk.find_original(job_id, rules.CALLBACK_DAYS)
        if not original:
            self._emit("not_a_callback", ctx)
            return {"linked": False, "_skip": ["callback_task", "callback_gate", "callback_apply"]}
        desk.link_callback(job_id, original, ctx.idem_key)
        desk.set_flag(job_id, "qa_review", True)
        desk.set_billing(job_id, "hold" if ctx.payload.get("bill_requested") else "no_charge")
        self._emit("callback_linked", ctx, original=original)
        return {"linked": True, "original": original, "_skip": [] if ctx.payload.get("bill_requested") else ["callback_gate", "callback_apply"]}

    def _callback_apply(self, ctx: StepContext) -> dict:
        self.p["desk"].set_billing(ctx.payload["job_id"], "billable")
        self._emit("callback_billing_approved", ctx)
        return {"billing": "billable"}

    def _estimate_draft(self, ctx: StepContext) -> dict:
        lines = self.p["desk"].price_lines(ctx.payload.get("problem", ""))
        if not lines:
            self._emit("estimate_needs_human", ctx, problem=ctx.payload.get("problem", ""))
            return {"drafted": False}
        self.p["desk"].draft_estimate(ctx.payload["job_id"], lines, ctx.idem_key)
        self._emit("estimate_drafted", ctx, problem=ctx.payload.get("problem", ""))
        return {"drafted": True, "lines": lines}

    # --- refrigerant, duplicate equipment, dispute -----------------------------------------------------------------------------

    def _cert_check(self, ctx: StepContext) -> dict:
        ok = self.p["desk"].certified(self._job(ctx)["tech"], rules.REFRIGERANT_CERT)
        return {"certified": ok, "_skip": ["cert_task"] if ok else []}

    def _refrigerant_log(self, ctx: StepContext) -> dict:
        job, desk = self._job(ctx), self.p["desk"]
        if not desk.certified(job["tech"], rules.REFRIGERANT_CERT):
            raise RuntimeError("no refrigerant certification on record for this technician")
        entry = {
            "job_id": job["id"],
            "tech": job["tech"],
            "cert": rules.REFRIGERANT_CERT,
            "type": ctx.payload.get("refrigerant", ""),
            "pounds": ctx.payload.get("pounds", 0),
        }
        desk.write_log(entry, ctx.idem_key)
        desk.set_flag(job["id"], "refrigerant_logged", True)
        self._emit("refrigerant_logged", ctx)
        return {"logged": True}

    def _merge_propose(self, ctx: StepContext) -> dict:
        found = self.p["desk"].duplicates(self._job(ctx)["customer"]["id"])
        if not found:
            return {"proposal": None, "_skip": ["merge_gate", "merge_apply"]}
        return {"proposal": found[0], "_payload": {"merge": found[0]}}

    def _merge_apply(self, ctx: StepContext) -> dict:
        merge = ctx.payload["merge"]
        self.p["desk"].merge_equipment(merge["keep"], merge["drop"], ctx.idem_key)
        self._emit("equipment_merged", ctx, **merge)
        return {"merged": True}

    def _dispute_set(self, ctx: StepContext) -> dict:
        job, desk = self._job(ctx), self.p["desk"]
        desk.set_flag(job["id"], "dispute_flag", True)
        desk.suppress(job["customer"]["id"])
        self._emit("dispute_opened", ctx)
        return {"suppressed": True}

    # --- change order, permit, substitution, warranty --------------------------------------------------------------------------

    def _signed_total(self, ctx: StepContext) -> bool:
        sig = self._job(ctx).get("signatures", {}).get("change_order") or {}
        return sig.get("amount") == ctx.payload.get("amount")

    def _change_check(self, ctx: StepContext) -> dict:
        over = float(ctx.payload.get("amount") or 0) > rules.CHANGE_ORDER_THRESHOLD
        signed = self._signed_total(ctx)
        skip = [] if over else ["change_gate", "change_sign_task"]
        if over and signed:
            skip = ["change_sign_task"]
        return {"over_threshold": over, "signed": signed, "_skip": skip}

    def _change_confirm(self, ctx: StepContext) -> dict:
        over = self._out(ctx, "change_check")["over_threshold"]
        if over and not self._signed_total(ctx):
            self._emit("work_blocked", ctx, reason="change order not signed for this total")
            raise RuntimeError("work blocked: the customer must sign the exact new total first")
        self.p["desk"].apply_change_order(ctx.payload["job_id"], {"amount": ctx.payload.get("amount"), "reason": ctx.payload.get("reason", "")}, ctx.idem_key)
        self._emit("change_order_applied", ctx, amount=ctx.payload.get("amount"))
        return {"applied": True}

    def _permit_apply(self, ctx: StepContext) -> dict:
        self.p["desk"].set_flag(ctx.payload["job_id"], "permit_ok", True)
        self._emit("permit_approved", ctx)
        return {"permit_ok": True}

    def _substitution_apply(self, ctx: StepContext) -> dict:
        sub = {"from": ctx.payload.get("from_sku", ""), "to": ctx.payload.get("to_sku", "")}
        self.p["desk"].apply_substitution(ctx.payload["job_id"], sub, ctx.idem_key)
        self._emit("substitution_approved", ctx, **sub)
        return {"substituted": True}

    def _warranty_submit(self, ctx: StepContext) -> dict:
        claim = {"job_id": ctx.payload["job_id"], "equipment": ctx.payload.get("equipment_id", ""), "failure": ctx.payload.get("failure", "")}
        self.p["desk"].submit_claim(claim, ctx.idem_key)
        self._emit("warranty_claim_submitted", ctx)
        return {"submitted": True}

    # --- offline sync ----------------------------------------------------------------------------------------------------------

    def _sync_apply(self, ctx: StepContext) -> dict:
        applied, conflicts, duplicates = self.p["desk"].sync(ctx.payload["job_id"], list(ctx.payload.get("events", [])))
        self._emit("offline_synced", ctx, applied=len(applied), conflicts=len(conflicts), duplicates=len(duplicates))
        return {
            "applied": applied,
            "conflicts": conflicts,
            "duplicates": duplicates,
            "_skip": [] if conflicts else ["sync_task"],
            "_payload": {"conflicts": conflicts},
        }
