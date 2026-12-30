"""invoice_to_cash (W6): from a finished job to money in the bank, and everything that can go wrong on the way.

One run per event, chosen by `kind`. `draft` builds the invoice from what was done (labor, parts, fees, tax), checks it against the signed estimate plus
change orders (any difference is a gate), sends it the same day with a payment link, then reminds soft, medium, firm and stops the moment it is paid, disputed
or the customer is suppressed. After 30 days a late fee and a collection escalation are each their own gate. Other kinds: progress (deposit or milestone
invoice), payment (posting, duplicates, partials, check mismatches), bank_deposit (match suggestions), edit, refund, credit, writeoff, plan (payment plan),
plan_charge (recurring billing with a retry schedule), vendor, batch, dispute, chargeback, notice (deceased or bankruptcy), judgment (tax, payroll, legal) and
ar_report. Disputes, legal or collections decisions and tax or payroll judgment only open a task. Text goes only through ConsentedTexts.
"""

from datetime import timedelta

from northcrest_workflows.engine import Retry, Step, StepContext, Workflow
from northcrest_workflows.invoice_to_cash import kpis, rules, templates
from northcrest_workflows.lead_response.ports import ConsentedTexts

KEY = "invoice_to_cash"
DAY = 86400
LADDER = ("owner",)


def _human(key: str, role: str, title: str, sla: float = 8 * 3600) -> Step:
    return Step(key, "human_only", "", role=role, escalate_to=LADDER, timeout_seconds=sla, title=title)


def _gate(key: str, kind: str, approvers: tuple[str, ...] = ("owner", "admin")) -> Step:
    return Step(key, "approval_gate", kind, timeout_seconds=3 * DAY, approvers=approvers)


def _auto(key: str) -> Step:
    return Step(key, "auto", f"ic.{key}", retry=Retry(2))


def _notify(key: str) -> Step:
    return Step(key, "notify", f"ic.{key}", retry=Retry(2))


def _wait(key: str, days: int) -> Step:
    return Step(key, "wait", timeout_seconds=days * DAY)


STEPS = (
    _auto("route"),
    # draft and send
    _auto("job_check"),
    _human("blocked_task", "admin", "The job is not ready to bill: fix what is missing, then bill it"),
    _auto("pre_check"),
    _human("tax_task", "admin", "Sales-tax case: the bookkeeper decides before this goes out"),
    _human("po_task", "admin", "The payer requires a PO number and none is on file"),
    _auto("draft_invoice"),
    _gate("diff_gate", "invoice_differs_from_estimate"),
    _auto("progress_draft"),
    _notify("send_invoice"),
    _wait("wait_r1", 3),
    _notify("remind_1"),
    _wait("wait_r2", 4),
    _notify("remind_2"),
    _wait("wait_r3", 7),
    _notify("remind_3"),
    _wait("wait_esc", 16),
    _auto("escalate_check"),
    _gate("latefee_gate", "late_fee"),
    _auto("latefee_apply"),
    _gate("escalate_gate", "collection_escalation"),
    _human("collections_task", "admin", "Collections decision: a person decides the next step, nothing is automatic", 24 * 3600),
    # payments
    _auto("post_payment"),
    _human("reconcile_task", "admin", "A payment does not match its invoice: reconcile it by hand"),
    _gate("refund_gate", "refund"),
    _auto("refund_apply"),
    _auto("bank_match"),
    _human("bank_task", "admin", "Unknown deposit: confirm which invoice it belongs to"),
    # edit, credit, write-off, payment plan, late fee request
    _auto("edit_check"),
    _gate("edit_gate", "invoice_edit_after_send"),
    _auto("edit_apply"),
    _gate("credit_gate", "credit"),
    _auto("credit_apply"),
    _gate("writeoff_gate", "write_off"),
    _auto("writeoff_apply"),
    _gate("plan_gate", "payment_plan"),
    _auto("plan_apply"),
    # recurring plan billing
    _auto("plan_charge"),
    _notify("plan_notice"),
    _wait("plan_w1", 1),
    _auto("plan_retry_1"),
    _wait("plan_w2", 2),
    _auto("plan_retry_2"),
    _wait("plan_w3", 2),
    _auto("plan_retry_3"),
    _human("plan_task", "admin", "The plan card kept failing: decide whether to pause, call or cancel"),
    # vendors and batches
    _auto("vendor_check"),
    _human("vendor_task", "admin", "Vendor bank details changed: verify by calling a number already on file, never the one in the request", 4 * 3600),
    _gate("vendor_gate", "vendor_payment"),
    _auto("vendor_pay"),
    _gate("batch_gate", "batch_charge"),
    _auto("batch_apply"),
    # disputes, chargebacks, notices, judgment
    _auto("dispute_flag"),
    _human("dispute_task", "admin", "Customer disputes the charge: a person handles it, all reminders are paused", 4 * 3600),
    _auto("chargeback_flag"),
    _gate("chargeback_gate", "chargeback_response"),
    _auto("chargeback_apply"),
    _auto("notice_stop"),
    _human("notice_task", "admin", "Deceased or bankruptcy notice: all automation is stopped, a person handles this", 4 * 3600),
    _human("judgment_task", "admin", "Tax, payroll or legal judgment: a person decides", 24 * 3600),
    _auto("ar_report"),
    _auto("finish"),
)
WORKFLOW = Workflow(KEY, "invoice.event", STEPS)
_ALL = tuple(step.key for step in STEPS)
_CADENCE = ("wait_r1", "remind_1", "wait_r2", "remind_2", "wait_r3", "remind_3", "wait_esc", "escalate_check")
_ESC = ("latefee_gate", "latefee_apply", "escalate_gate", "collections_task")
_PLAN = ("plan_charge", "plan_notice", "plan_w1", "plan_retry_1", "plan_w2", "plan_retry_2", "plan_w3", "plan_retry_3", "plan_task")
PATHS = {
    "draft": ("job_check", "blocked_task", "pre_check", "tax_task", "po_task", "draft_invoice", "diff_gate", "send_invoice", *_CADENCE, *_ESC),
    "progress": ("progress_draft", "send_invoice"),
    "payment": ("post_payment", "reconcile_task", "refund_gate", "refund_apply"),
    "bank_deposit": ("bank_match", "bank_task"),
    "edit": ("edit_check", "edit_gate", "edit_apply"),
    "refund": ("refund_gate", "refund_apply"),
    "credit": ("credit_gate", "credit_apply"),
    "writeoff": ("writeoff_gate", "writeoff_apply"),
    "plan": ("plan_gate", "plan_apply"),
    "plan_charge": _PLAN,
    "vendor": ("vendor_check", "vendor_task", "vendor_gate", "vendor_pay"),
    "batch": ("batch_gate", "batch_apply"),
    "dispute": ("dispute_flag", "dispute_task"),
    "chargeback": ("chargeback_flag", "chargeback_gate", "chargeback_apply"),
    "notice": ("notice_stop", "notice_task"),
    "judgment": ("judgment_task",),
    "ar_report": ("ar_report",),
}
HUMAN_ONLY_KINDS = ("dispute", "notice", "judgment")
_TONES = {"remind_1": "soft", "remind_2": "medium", "remind_3": "firm"}


class InvoiceToCash:
    def __init__(self, desk, consent, texts, clock, events) -> None:
        self.p = {"desk": desk, "clock": clock, "events": events}
        self._sender = ConsentedTexts(consent, texts)

    def handlers(self) -> dict:
        names = [s.key for s in STEPS if s.type in ("auto", "notify")]
        return {f"ic.{name}": getattr(self, f"_{name}") for name in names}

    def context(self, run: dict) -> dict:
        pay, out = run.get("payload") or {}, run.get("outputs") or {}
        return {
            "kind": pay.get("kind", "draft"),
            "invoice_id": pay.get("invoice_id") or out.get("draft_invoice", {}).get("invoice_id", ""),
            "amount": pay.get("amount", 0),
        }

    # --- helpers ---------------------------------------------------------------------------------------------------------------

    def _out(self, ctx: StepContext, key: str) -> dict:
        return (ctx.outputs or {}).get(key, {})

    def _emit(self, name: str, **data) -> None:
        self.p["events"].emit(name, data)

    def _inv_id(self, ctx: StepContext) -> str:
        return ctx.payload.get("invoice_id") or self._out(ctx, "draft_invoice").get("invoice_id") or self._out(ctx, "progress_draft").get("invoice_id", "")

    def _inv(self, ctx: StepContext) -> dict:
        return self.p["desk"].invoice(self._inv_id(ctx))

    def _blocked_reason(self, inv: dict) -> str:
        """Why no automatic text may go to this customer, or an empty string."""
        desk = self.p["desk"]
        if desk.suppressed(inv["customer"]["id"]) or desk.disputed(inv["id"]):
            return "suppressed"
        return ""

    def _send(self, inv: dict, body: str, tag: str, ctx: StepContext) -> dict:
        """The only way this workflow texts a customer: never to a suppressed or disputed one, and only with consent."""
        why = self._blocked_reason(inv)
        if why:
            return {"sent": False, "reason": why}
        result = self._sender.send(inv["bill_to"]["phone"], body, f"{ctx.idem_key}:{tag}")
        return {"sent": bool(result.get("sent")), "reason": result.get("reason", "")}

    def _skip_rest(self, route_kind: str, *keep: str) -> list[str]:
        return [k for k in PATHS[route_kind] if k not in keep]

    # --- routing ---------------------------------------------------------------------------------------------------------------

    def _route(self, ctx: StepContext) -> dict:
        kind = ctx.payload.get("kind", "draft")
        if kind not in PATHS:
            raise ValueError(f"Unknown invoice event: {kind}")
        keep = set(PATHS[kind]) | {"route", "finish"}
        return {"path": kind, "_skip": [key for key in _ALL if key not in keep]}

    def _finish(self, ctx: StepContext) -> dict:
        return {"path": self._out(ctx, "route").get("path", "")}

    # --- draft and send --------------------------------------------------------------------------------------------------------

    def _job_check(self, ctx: StepContext) -> dict:
        missing = self.p["desk"].job(ctx.payload["job_id"]).get("blocked_by", [])
        if missing:
            self._emit("invoice_blocked", job_id=ctx.payload["job_id"], missing=missing)
            return {"blocked": True, "missing": missing, "_skip": self._skip_rest("draft", "job_check", "blocked_task")}
        return {"blocked": False, "_skip": ["blocked_task"]}

    def _pre_check(self, ctx: StepContext) -> dict:
        cust = self.p["desk"].customer(ctx.payload["customer_id"])
        flags = rules.tax_flags(cust)
        po_missing = bool(ctx.payload.get("po_required")) and not ctx.payload.get("po")
        if flags:
            self._emit("tax_flagged", flags=flags, customer_id=cust["id"])
        return {"tax_flags": flags, "po_missing": po_missing, "_skip": ([] if flags else ["tax_task"]) + ([] if po_missing else ["po_task"])}

    def _draft_invoice(self, ctx: StepContext) -> dict:
        desk, pay = self.p["desk"], ctx.payload
        job, cust = desk.job(pay["job_id"]), desk.customer(pay["customer_id"])
        taxable = not (cust.get("tax_exempt_claimed") and cust.get("tax_cert"))
        built = rules.build_invoice(job, desk.tax_rate(cust.get("jurisdiction", "home")), taxable)
        expected = rules.expected_total(desk.estimate_for(pay["job_id"]))
        differs = rules.differs(built["total"], expected)
        payer = pay.get("bill_to") or {"name": cust["name"], "phone": cust["phone"]}
        terms = int(pay.get("terms_days") or 0) or (30 if pay.get("bill_to") else 7)
        record = {**built, "job_id": pay["job_id"], "customer": cust, "bill_to": payer, "po": pay.get("po", ""), "terms_days": terms, "kind": "final"}
        record |= {
            "status": "draft",
            "job_completed_at": job.get("completed_at", ""),
            "expected_total": expected,
            "paid": 0.0,
            "balance": built["total"],
            "version": 1,
        }
        inv_id = desk.create_invoice(record, ctx.idem_key)
        self._emit("invoice_drafted", invoice_id=inv_id, total=built["total"], differs=differs)
        return {
            "invoice_id": inv_id,
            "total": built["total"],
            "differs": differs,
            "expected": expected,
            "_skip": [] if differs else ["diff_gate"],
            "_payload": {"invoice_id": inv_id},
        }

    def _send_invoice(self, ctx: StepContext) -> dict:
        desk, inv = self.p["desk"], self._inv(ctx)
        now = self.p["clock"].now()
        due = (now + timedelta(days=inv["terms_days"])).isoformat()
        link = desk.link(inv["id"])
        desk.update_invoice(inv["id"], {"status": "sent", "sent_at": now.isoformat(), "due": due, "link": link})
        body = templates.fill(templates.SEND, inv["bill_to"]["name"], link, due[:10], rules.money_text(inv["total"]))
        result = self._send(inv, body, "send", ctx)
        self._emit("invoice_sent", invoice_id=inv["id"], text_sent=result["sent"])
        return {**result, "link": link, "due": due}

    def _remind(self, ctx: StepContext, key: str) -> dict:
        inv = self._inv(ctx)
        reason = self._reminder_hold(inv)
        if reason:
            return {"sent": False, "reason": reason}
        body = templates.fill(templates.TONES[_TONES[key]], inv["bill_to"]["name"], inv["link"], inv["due"][:10], rules.money_text(inv["balance"]))
        self._emit("invoice_reminder", invoice_id=inv["id"], tone=_TONES[key])
        return self._send(inv, body, key, ctx)

    def _reminder_hold(self, inv: dict) -> str:
        now = self.p["clock"].now()
        if inv["status"] not in rules.OPEN:
            return inv["status"]
        if self._blocked_reason(inv):
            return "suppressed"
        if rules.is_holiday(now, self.p["desk"].holidays()):
            return "holiday"
        return "not_due" if inv["terms_days"] > 7 and now.isoformat() < inv["due"] else ""

    def _remind_1(self, ctx: StepContext) -> dict:
        return self._remind(ctx, "remind_1")

    def _remind_2(self, ctx: StepContext) -> dict:
        return self._remind(ctx, "remind_2")

    def _remind_3(self, ctx: StepContext) -> dict:
        return self._remind(ctx, "remind_3")

    def _escalate_check(self, ctx: StepContext) -> dict:
        inv = self._inv(ctx)
        late = self.p["clock"].now().isoformat() >= inv["due"]
        if inv["status"] in rules.OPEN and not self._blocked_reason(inv) and late:
            return {"escalate": True}
        return {"escalate": False, "_skip": list(_ESC)}

    def _latefee_apply(self, ctx: StepContext) -> dict:
        inv = self._inv(ctx)
        fee = rules.late_fee(inv["balance"])
        self.p["desk"].add_fee(inv["id"], fee, ctx.idem_key)
        self._emit("late_fee_applied", invoice_id=inv["id"], fee=fee)
        return {"fee": fee}

    def _progress_draft(self, ctx: StepContext) -> dict:
        """A deposit or milestone invoice for a share of the signed estimate. It matches the estimate by construction, so it needs no gate."""
        desk, pay = self.p["desk"], ctx.payload
        total = rules.expected_total(desk.estimate_for(pay["job_id"]))
        if total is None:
            raise ValueError("no signed estimate to bill a deposit or milestone against")
        amount = rules.money(total * float(pay["percent"]) / 100)
        cust = desk.customer(pay["customer_id"])
        record = {"job_id": pay["job_id"], "customer": cust, "bill_to": {"name": cust["name"], "phone": cust["phone"]}, "po": "", "terms_days": 7}
        record |= {"lines": [{"kind": pay.get("label", "milestone"), "amount": amount}], "subtotal": amount, "tax": 0.0, "total": amount, "kind": "progress"}
        record |= {"status": "draft", "paid": 0.0, "balance": amount, "version": 1, "job_completed_at": "", "expected_total": total}
        inv_id = desk.create_invoice(record, ctx.idem_key)
        self._emit("progress_invoice_drafted", invoice_id=inv_id, amount=amount, percent=float(pay["percent"]))
        return {"invoice_id": inv_id, "amount": amount, "_payload": {"invoice_id": inv_id}}

    # --- payments --------------------------------------------------------------------------------------------------------------

    def _post_payment(self, ctx: StepContext) -> dict:
        desk, pay = self.p["desk"], ctx.payload
        inv = desk.invoice(pay["invoice_id"])
        if desk.has_payment(pay["payment_id"]):
            self._emit("duplicate_payment_flagged", invoice_id=inv["id"], payment_id=pay["payment_id"])
            return {"result": "duplicate", "_skip": ["reconcile_task"]}
        problem = rules.payment_problem(inv, pay)
        if problem:
            desk.hold_payment(inv["id"], pay, problem)
            self._emit("payment_held", invoice_id=inv["id"], problem=problem)
            return {"result": "held", "problem": problem, "_skip": ["refund_gate", "refund_apply"]}
        new = rules.apply_payment(inv, pay["amount"])
        desk.record_payment(inv["id"], pay["payment_id"], pay["amount"], new, self.p["clock"].now().isoformat())
        self._emit("payment_posted" if new["status"] == "paid" else "payment_partial", invoice_id=inv["id"], amount=pay["amount"], balance=new["balance"])
        return {"result": new["status"], "balance": new["balance"], "_skip": ["reconcile_task", "refund_gate", "refund_apply"]}

    def _refund_apply(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        self.p["desk"].refund(pay["invoice_id"], float(pay["amount"]), pay.get("payment_id", ""), ctx.idem_key)
        self._emit("refund_issued", invoice_id=pay["invoice_id"], amount=float(pay["amount"]))
        return {"refunded": float(pay["amount"])}

    def _bank_match(self, ctx: StepContext) -> dict:
        desk, dep = self.p["desk"], ctx.payload["deposit"]
        suggestions = rules.match_deposit(dep, desk.invoices())
        best = rules.auto_match(suggestions)
        self._emit("bank_deposit_matched", suggestions=suggestions, auto=bool(best))
        if not best:
            return {"suggestions": suggestions, "auto": False}
        inv = desk.invoice(best["invoice_id"])
        new = rules.apply_payment(inv, dep["amount"])
        desk.record_payment(inv["id"], dep["id"], dep["amount"], new, self.p["clock"].now().isoformat())
        return {"suggestions": suggestions, "auto": True, "posted": inv["id"], "_skip": ["bank_task"]}

    # --- edit, credit, write-off, payment plan ---------------------------------------------------------------------------------

    def _edit_check(self, ctx: StepContext) -> dict:
        inv = self._inv(ctx)
        if inv["status"] == "draft":
            return {"after_send": False, "_skip": ["edit_gate"]}
        return {"after_send": True}

    def _edit_apply(self, ctx: StepContext) -> dict:
        inv = self._inv(ctx)
        new_id = self.p["desk"].revise_invoice(inv["id"], ctx.payload.get("changes", {}), ctx.idem_key)
        self._emit("invoice_edited", old=inv["id"], new=new_id, after_send=inv["status"] != "draft")
        return {"invoice_id": new_id}

    def _credit_apply(self, ctx: StepContext) -> dict:
        self.p["desk"].credit(ctx.payload["invoice_id"], float(ctx.payload["amount"]), ctx.idem_key)
        self._emit("credit_issued", invoice_id=ctx.payload["invoice_id"], amount=float(ctx.payload["amount"]))
        return {"credited": float(ctx.payload["amount"])}

    def _writeoff_apply(self, ctx: StepContext) -> dict:
        amount = self.p["desk"].write_off(ctx.payload["invoice_id"], ctx.idem_key)
        self._emit("written_off", invoice_id=ctx.payload["invoice_id"], amount=amount)
        return {"written_off": amount}

    def _plan_apply(self, ctx: StepContext) -> dict:
        self.p["desk"].set_payment_plan(ctx.payload["invoice_id"], ctx.payload["installments"], ctx.idem_key)
        self._emit("payment_plan_set", invoice_id=ctx.payload["invoice_id"], installments=len(ctx.payload["installments"]))
        return {"installments": len(ctx.payload["installments"])}

    # --- recurring plan billing ------------------------------------------------------------------------------------------------

    def _charge(self, ctx: StepContext, attempt: int) -> bool:
        pay = ctx.payload
        done = self.p["desk"].charge_plan(pay["plan_id"], float(pay["amount"]), f"{ctx.idem_key}:{attempt}")
        self._emit("plan_charge_ok" if done else "plan_charge_failed", plan_id=pay["plan_id"], attempt=attempt)
        return done

    def _plan_charge(self, ctx: StepContext) -> dict:
        if self._charge(ctx, 0):
            return {"charged": True, "_skip": self._skip_rest("plan_charge", "plan_charge")}
        return {"charged": False}

    def _plan_notice(self, ctx: StepContext) -> dict:
        plan = self.p["desk"].plan(ctx.payload["plan_id"])
        inv = {"customer": plan["customer"], "bill_to": plan["customer"], "id": ctx.payload["plan_id"]}
        body = templates.fill(templates.PLAN_DECLINED, plan["customer"]["name"], plan["update_link"])
        return self._send(inv, body, "plan_notice", ctx)

    def _retry(self, ctx: StepContext, n: int) -> dict:
        if not self._charge(ctx, n):
            return {"charged": False}
        order = list(PATHS["plan_charge"])
        return {"charged": True, "_skip": order[order.index(f"plan_retry_{n}") + 1 :]}

    def _plan_retry_1(self, ctx: StepContext) -> dict:
        return self._retry(ctx, 1)

    def _plan_retry_2(self, ctx: StepContext) -> dict:
        return self._retry(ctx, 2)

    def _plan_retry_3(self, ctx: StepContext) -> dict:
        return self._retry(ctx, 3)

    # --- vendors and batches ---------------------------------------------------------------------------------------------------

    def _vendor_check(self, ctx: StepContext) -> dict:
        vendor = self.p["desk"].vendor(ctx.payload["vendor_id"])
        if rules.vendor_bank_changed(vendor, ctx.payload):
            self._emit("vendor_bank_change_attempt", vendor_id=vendor["id"])
            return {"changed": True, "_skip": ["vendor_gate", "vendor_pay"]}
        return {"changed": False, "_skip": ["vendor_task"]}

    def _vendor_pay(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        self.p["desk"].pay_vendor(pay["vendor_id"], float(pay["amount"]), ctx.idem_key)
        self._emit("vendor_paid", vendor_id=pay["vendor_id"], amount=float(pay["amount"]))
        return {"paid": float(pay["amount"])}

    def _batch_apply(self, ctx: StepContext) -> dict:
        desk, done, skipped = self.p["desk"], [], []
        for row in ctx.payload["charges"]:
            inv = desk.invoice(row["invoice_id"])
            if self._blocked_reason(inv) or inv["status"] not in rules.OPEN:
                skipped.append(inv["id"])
            else:
                desk.charge_invoice(inv["id"], inv["balance"], f"{ctx.idem_key}:{inv['id']}", self.p["clock"].now().isoformat())
                done.append(inv["id"])
        self._emit("batch_charged", charged=done, skipped=skipped)
        return {"charged": done, "skipped": skipped}

    # --- disputes, chargebacks, notices ----------------------------------------------------------------------------------------

    def _dispute_flag(self, ctx: StepContext) -> dict:
        inv = self._inv(ctx)
        self.p["desk"].set_dispute(inv["id"], inv["customer"]["id"], ctx.payload.get("reason", ""))
        self._emit("dispute_opened", invoice_id=inv["id"])
        return {"flagged": True}

    def _chargeback_flag(self, ctx: StepContext) -> dict:
        inv = self._inv(ctx)
        self.p["desk"].set_dispute(inv["id"], inv["customer"]["id"], "chargeback")
        self._emit("chargeback_received", invoice_id=inv["id"])
        return {"flagged": True}

    def _chargeback_apply(self, ctx: StepContext) -> dict:
        self.p["desk"].submit_chargeback_response(ctx.payload["invoice_id"], ctx.payload.get("evidence", []), ctx.idem_key)
        self._emit("chargeback_response_submitted", invoice_id=ctx.payload["invoice_id"])
        return {"submitted": True}

    def _notice_stop(self, ctx: StepContext) -> dict:
        self.p["desk"].stop_customer(ctx.payload["customer_id"], ctx.payload.get("notice", ""))
        self._emit("automation_stopped", customer_id=ctx.payload["customer_id"], notice=ctx.payload.get("notice", ""))
        return {"stopped": True}

    # --- reporting -------------------------------------------------------------------------------------------------------------

    def _ar_report(self, ctx: StepContext) -> dict:
        dash = kpis.ar_dashboard(self.p["desk"].invoices(), self.p["clock"].now())
        self._emit("ar_report", **dash)
        return dash
