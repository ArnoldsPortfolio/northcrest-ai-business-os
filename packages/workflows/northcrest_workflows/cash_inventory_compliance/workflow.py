"""cash_inventory_compliance (W8): cash, stock and credentials.

One run per event, chosen by `kind`. This workflow sends no text or email to a customer, so it has no consent check; it alerts staff, drafts orders and
proposals, and gates every action that spends or moves money, changes a price, or overrides a license rule. It never moves money: a payroll shortfall
is an alert and a task.

Kinds: forecast, accuracy, costing, offpeak (cash); reorder, price_check, shortage, stock_count, writeoff, returns (stock); bill, vendor_change,
payroll (money out); credentials, assign, cred_expired, exception, permit, permit_result (compliance).
"""

from northcrest_workflows.cash_inventory_compliance import rules
from northcrest_workflows.engine import Retry, Step, StepContext, Workflow

KEY = "cash_inventory_compliance"
DAY = 86400
LADDER = ("owner",)
PO_LIMIT = 1000.0


def _human(key: str, role: str, title: str, sla: float = 8 * 3600) -> Step:
    return Step(key, "human_only", "", role=role, escalate_to=LADDER, timeout_seconds=sla, title=title)


def _gate(key: str, kind: str, approvers: tuple[str, ...] = ("owner", "admin")) -> Step:
    return Step(key, "approval_gate", kind, timeout_seconds=3 * DAY, approvers=approvers)


def _auto(key: str) -> Step:
    return Step(key, "auto", f"ci.{key}", retry=Retry(2))


STEPS = (
    _auto("route"),
    # cash
    _auto("forecast_build"),
    _auto("shortfall_alert"),
    _human("shortfall_task", "admin", "Cash is projected to fall short: decide what to do. Nothing moves automatically", 4 * 3600),
    _auto("accuracy_report"),
    _auto("costing_report"),
    _auto("offpeak_propose"),
    _human("offpeak_task", "admin", "Slow season ahead: decide which cost actions to take"),
    # inventory
    _auto("reorder_suggest"),
    _auto("po_draft"),
    _gate("po_gate", "purchase_order_over_limit"),
    _auto("po_submit"),
    _auto("price_flag"),
    _gate("pricebook_gate", "price_book_change", ("owner",)),
    _auto("pricebook_apply"),
    _auto("shortage_find"),
    _gate("substitution_gate", "part_substitution"),
    _auto("substitution_apply"),
    _auto("count_check"),
    _human("variance_task", "owner", "Stock count is off by more than the limit: the owner reviews", 8 * 3600),
    _auto("count_apply"),
    _gate("writeoff_gate", "write_off"),
    _auto("writeoff_apply"),
    _auto("returns_sweep"),
    _human("returns_task", "admin", "Warranty part returns are near or past their deadline"),
    # money out
    _auto("bill_check"),
    _human("bill_task", "admin", "Vendor bill is held: duplicate, or the vendor is not approved"),
    _gate("vendor_pay_gate", "vendor_payment"),
    _auto("vendor_pay"),
    _auto("vendor_check"),
    _human("verify_task", "admin", "Verify by phone, calling a number already on file, then record who you spoke to", 4 * 3600),
    _auto("verify_record"),
    _gate("vendor_change_gate", "new_vendor_or_bank_change"),
    _auto("vendor_change_apply"),
    _auto("payroll_check"),
    _gate("payroll_gate", "payroll"),
    _auto("payroll_apply"),
    # compliance
    _auto("credential_sweep"),
    _auto("assign_check"),
    _auto("pull_tech"),
    _human("replace_task", "admin", "A credential expired after dispatch: approve a replacement for the pulled jobs", 2 * 3600),
    _gate("exception_gate", "license_exception", ("owner",)),
    _auto("exception_apply"),
    _gate("permit_gate", "permit_submission"),
    _auto("permit_submit"),
    _auto("permit_result"),
    _human("result_task", "admin", "Inspection failed or permit denied: the invoice is on hold, decide the next step"),
    _auto("finish"),
)
WORKFLOW = Workflow(KEY, "cash.event", STEPS)
_ALL = tuple(step.key for step in STEPS)
PATHS = {
    "forecast": ("forecast_build", "shortfall_alert", "shortfall_task"),
    "accuracy": ("accuracy_report",),
    "costing": ("costing_report",),
    "offpeak": ("offpeak_propose", "offpeak_task"),
    "reorder": ("reorder_suggest", "po_draft", "po_gate", "po_submit"),
    "price_check": ("price_flag", "pricebook_gate", "pricebook_apply"),
    "shortage": ("shortage_find", "substitution_gate", "substitution_apply"),
    "stock_count": ("count_check", "variance_task", "count_apply"),
    "writeoff": ("writeoff_gate", "writeoff_apply"),
    "returns": ("returns_sweep", "returns_task"),
    "bill": ("bill_check", "bill_task", "vendor_pay_gate", "vendor_pay"),
    "vendor_change": ("vendor_check", "verify_task", "verify_record", "vendor_change_gate", "vendor_change_apply"),
    "payroll": ("payroll_check", "payroll_gate", "payroll_apply"),
    "credentials": ("credential_sweep",),
    "assign": ("assign_check",),
    "cred_expired": ("pull_tech", "replace_task"),
    "exception": ("exception_gate", "exception_apply"),
    "permit": ("permit_gate", "permit_submit"),
    "permit_result": ("permit_result", "result_task"),
}
HUMAN_ONLY_KINDS = ("offpeak",)


class CashInventoryCompliance:
    def __init__(self, desk, clock, events) -> None:
        self.p = {"desk": desk, "clock": clock, "events": events}

    def handlers(self) -> dict:
        names = [s.key for s in STEPS if s.type in ("auto", "notify")]
        return {f"ci.{name}": getattr(self, f"_{name}") for name in names}

    def context(self, run: dict) -> dict:
        pay, out = run.get("payload") or {}, run.get("outputs") or {}
        return {
            "kind": pay.get("kind", ""),
            "forecast": out.get("forecast_build", {}).get("weeks", []),
            "proposal": out.get("pull_tech", {}).get("proposals", []),
        }

    # --- helpers ---------------------------------------------------------------------------------------------------------------

    def _out(self, ctx: StepContext, key: str) -> dict:
        return (ctx.outputs or {}).get(key, {})

    def _emit(self, name: str, **data) -> None:
        self.p["events"].emit(name, data)

    def _today(self):
        return self.p["clock"].now().date()

    def _alert(self, subject: str, **data) -> None:
        """Tells staff. This workflow never contacts a customer."""
        self.p["desk"].notify_staff(subject, data)
        self._emit("staff_alerted", subject=subject)

    def _route(self, ctx: StepContext) -> dict:
        kind = ctx.payload.get("kind", "")
        if kind not in PATHS:
            raise ValueError(f"Unknown cash, inventory or compliance event: {kind}")
        keep = set(PATHS[kind]) | {"route", "finish"}
        return {"path": kind, "_skip": [key for key in _ALL if key not in keep]}

    def _finish(self, ctx: StepContext) -> dict:
        return {"path": self._out(ctx, "route").get("path", "")}

    # --- cash ------------------------------------------------------------------------------------------------------------------

    def _forecast_build(self, ctx: StepContext) -> dict:
        desk, today = self.p["desk"], self._today()
        inputs = desk.cash_inputs()
        weeks = rules.cash_forecast(inputs, today)
        desk.save_forecast(today.isoformat(), weeks)
        short = rules.shortfalls(weeks, inputs["min_cash"])
        pay_short = sorted(set(short) & set(rules.payroll_weeks(inputs, today)))
        self._emit("cash_forecast_built", shortfall_weeks=short, payroll_shortfall_weeks=pay_short)
        return {"weeks": weeks, "shortfall_weeks": short, "payroll_shortfall_weeks": pay_short, "_skip": [] if short else ["shortfall_alert", "shortfall_task"]}

    def _shortfall_alert(self, ctx: StepContext) -> dict:
        out = self._out(ctx, "forecast_build")
        self._alert("Projected cash shortfall", weeks=out["shortfall_weeks"], payroll_weeks=out["payroll_shortfall_weeks"])
        if out["payroll_shortfall_weeks"]:
            self._emit("payroll_shortfall_alert", weeks=out["payroll_shortfall_weeks"])
        return {"alerted": True}

    def _accuracy_report(self, ctx: StepContext) -> dict:
        report = rules.accuracy(self.p["desk"].forecast_records(self._today().isoformat()))
        self._emit("forecast_accuracy", **report)
        return report

    def _costing_report(self, ctx: StepContext) -> dict:
        desk = self.p["desk"]
        rows = [rules.job_cost(j, desk.cost_rates()) for j in desk.completed_jobs()]
        by_tech, by_type = rules.group_margin(rows, "tech"), rules.group_margin(rows, "job_type")
        flagged = {"techs": rules.busy_not_profitable(by_tech), "job_types": rules.busy_not_profitable(by_type)}
        self._emit("job_costing", by_tech=by_tech, by_type=by_type, busy_not_profitable=flagged)
        return {"jobs": rows, "by_tech": by_tech, "by_type": by_type, "busy_not_profitable": flagged}

    def _offpeak_propose(self, ctx: StepContext) -> dict:
        season = self.p["desk"].cash_inputs()["seasonality"]
        month = rules.MONTHS[self._today().month - 1]
        slow = sorted(season, key=lambda m: season[m])[:4]
        actions = list(rules.COST_ACTIONS) if month in slow or ctx.payload.get("force") else []
        self._emit("offpeak_actions_proposed", month=month, actions=actions)
        return {"month": month, "actions": actions, "_skip": [] if actions else ["offpeak_task"]}

    # --- inventory -------------------------------------------------------------------------------------------------------------

    def _reorder_suggest(self, ctx: StepContext) -> dict:
        suggestions = rules.reorder(self.p["desk"].stock_items())
        self._emit("reorder_suggested", skus=[s["sku"] for s in suggestions])
        return {"suggestions": suggestions, "_skip": [] if suggestions else ["po_draft", "po_gate", "po_submit"]}

    def _po_draft(self, ctx: StepContext) -> dict:
        desk, lines = self.p["desk"], self._out(ctx, "reorder_suggest")["suggestions"]
        total = rules.money(sum(line["total"] for line in lines))
        bad = sorted({line["vendor_id"] for line in lines if not desk.vendor_ok(line["vendor_id"])})
        if bad:
            self._emit("po_blocked_unapproved_vendor", vendors=bad)
            return {"drafted": False, "blocked_vendors": bad, "_skip": ["po_gate", "po_submit"]}
        po_id = desk.draft_po(lines, total, ctx.idem_key)
        self._emit("po_drafted", po_id=po_id, total=total)
        return {"drafted": True, "po_id": po_id, "total": total, "_skip": [] if total > PO_LIMIT else ["po_gate"], "_payload": {"po_id": po_id, "total": total}}

    def _po_submit(self, ctx: StepContext) -> dict:
        self.p["desk"].submit_po(self._out(ctx, "po_draft")["po_id"], ctx.idem_key)
        self._emit("po_submitted", po_id=self._out(ctx, "po_draft")["po_id"])
        return {"submitted": True}

    def _price_flag(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        change = rules.price_change(float(pay["old_cost"]), float(pay["new_cost"]))
        if change < rules.PRICE_SPIKE:
            return {"spike": False, "change": change, "_skip": ["pricebook_gate", "pricebook_apply"]}
        proposal = self.p["desk"].propose_price_update(pay["sku"], float(pay["new_cost"]), change, ctx.idem_key)
        self._emit("vendor_price_spike", sku=pay["sku"], change=change)
        return {"spike": True, "change": change, "proposal": proposal}

    def _pricebook_apply(self, ctx: StepContext) -> dict:
        version = self.p["desk"].apply_price_update(self._out(ctx, "price_flag")["proposal"], ctx.idem_key)
        self._emit("price_book_updated", version=version)
        return {"version": version}

    def _shortage_find(self, ctx: StepContext) -> dict:
        alts = self.p["desk"].alternates(ctx.payload["sku"])
        self._emit("shortage_alternates_proposed", sku=ctx.payload["sku"], alternates=alts)
        return {"alternates": alts, "_skip": [] if alts else ["substitution_gate", "substitution_apply"]}

    def _substitution_apply(self, ctx: StepContext) -> dict:
        choice = ctx.payload.get("choose") or self._out(ctx, "shortage_find")["alternates"][0]
        self.p["desk"].substitute(ctx.payload["sku"], choice, ctx.payload.get("job_id", ""), ctx.idem_key)
        self._emit("substitution_applied", sku=ctx.payload["sku"], to=choice)
        return {"substituted": choice}

    def _count_check(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        var = rules.variance(int(pay["expected"]), int(pay["counted"]))
        if var > rules.VARIANCE_OWNER:
            self._emit("stock_variance_flagged", sku=pay["sku"], variance=var, location=pay.get("location", ""))
            return {"variance": var, "over": True, "_skip": ["count_apply"]}
        return {"variance": var, "over": False, "_skip": ["variance_task"]}

    def _count_apply(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        self.p["desk"].adjust_stock(pay["sku"], pay.get("location", ""), int(pay["counted"]), ctx.idem_key)
        return {"adjusted": int(pay["counted"])}

    def _writeoff_apply(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        self.p["desk"].write_off_stock(pay["sku"], int(pay["qty"]), pay.get("reason", ""), ctx.idem_key)
        self._emit("stock_written_off", sku=pay["sku"], qty=int(pay["qty"]))
        return {"written_off": int(pay["qty"])}

    def _returns_sweep(self, ctx: StepContext) -> dict:
        today, soon, missed = self._today(), [], []
        for ret in self.p["desk"].open_returns():
            left = rules.days_left(ret["deadline"], today)
            (missed if left < 0 else soon if left <= rules.RETURN_WARN_DAYS else []).append(ret["id"])
        self._emit("return_deadlines", due_soon=soon, missed=missed)
        return {"due_soon": soon, "missed": missed, "_skip": [] if soon or missed else ["returns_task"]}

    # --- money out -------------------------------------------------------------------------------------------------------------

    def _bill_check(self, ctx: StepContext) -> dict:
        desk, bill = self.p["desk"], ctx.payload
        key = rules.bill_key(bill)
        if desk.bill_seen(key):
            self._emit("duplicate_vendor_bill", vendor_id=bill["vendor_id"], number=bill["number"])
            return {"held": True, "reason": "duplicate", "_skip": ["vendor_pay_gate", "vendor_pay"]}
        if not desk.vendor_ok(bill["vendor_id"]):
            self._emit("bill_from_unapproved_vendor", vendor_id=bill["vendor_id"])
            return {"held": True, "reason": "vendor_not_approved", "_skip": ["vendor_pay_gate", "vendor_pay"]}
        desk.record_bill(key, bill, ctx.idem_key)
        return {"held": False, "_skip": ["bill_task"]}

    def _vendor_pay(self, ctx: StepContext) -> dict:
        bill = ctx.payload
        self.p["desk"].pay_vendor(bill["vendor_id"], float(bill["amount"]), rules.bill_key(bill), ctx.idem_key)
        self._emit("vendor_paid", vendor_id=bill["vendor_id"], amount=float(bill["amount"]))
        return {"paid": float(bill["amount"])}

    def _vendor_check(self, ctx: StepContext) -> dict:
        desk, pay = self.p["desk"], ctx.payload
        desk.block_vendor(pay["vendor_id"], "bank details changed" if pay.get("bank_account") else "new vendor")
        self._emit("vendor_blocked_for_verification", vendor_id=pay["vendor_id"], bank_change=bool(pay.get("bank_account")))
        self._alert("Vendor change needs phone verification", vendor_id=pay["vendor_id"])
        return {"blocked": True}

    def _verify_record(self, ctx: StepContext) -> dict:
        record = self.p["desk"].verification(ctx.payload["vendor_id"])
        if not record:
            self._emit("verification_missing", vendor_id=ctx.payload["vendor_id"])
            return {"verified": False, "_skip": ["vendor_change_gate", "vendor_change_apply"]}
        return {"verified": True, "by": record["by"]}

    def _vendor_change_apply(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        self.p["desk"].apply_vendor_change(pay["vendor_id"], pay.get("bank_account", ""), ctx.idem_key)
        self._emit("vendor_change_applied", vendor_id=pay["vendor_id"])
        return {"applied": True}

    def _payroll_check(self, ctx: StepContext) -> dict:
        desk, today = self.p["desk"], self._today()
        inputs = desk.cash_inputs()
        weeks = rules.cash_forecast(inputs, today)
        short = sorted(set(rules.shortfalls(weeks, 0)) & set(rules.payroll_weeks(inputs, today)))
        if short:
            self._alert("Payroll may not be covered", weeks=short)
            self._emit("payroll_shortfall_alert", weeks=short)
        return {"shortfall_weeks": short}

    def _payroll_apply(self, ctx: StepContext) -> dict:
        self.p["desk"].submit_payroll(ctx.payload["period"], ctx.idem_key)
        self._emit("payroll_submitted", period=ctx.payload["period"])
        return {"submitted": ctx.payload["period"]}

    # --- compliance ------------------------------------------------------------------------------------------------------------

    def _credential_sweep(self, ctx: StepContext) -> dict:
        desk = self.p["desk"]
        alerts = rules.due_alerts(desk.credentials(), self._today(), desk.alerted())
        for alert in alerts:
            desk.mark_alerted(alert["id"], alert["threshold"])
            self._alert("Credential expiring" if alert["threshold"] else "Credential expired", **alert)
        self._emit("credential_alerts", alerts=alerts)
        return {"alerts": alerts}

    def _assign_check(self, ctx: StepContext) -> dict:
        desk, pay = self.p["desk"], ctx.payload
        result = rules.assignable(pay["job_type"], desk.credentials(pay["tech_id"]), self._today(), desk.exceptions())
        if not result["allowed"]:
            self._emit("assignment_blocked", tech_id=pay["tech_id"], job_type=pay["job_type"], missing=result["missing"])
        return result

    def _pull_tech(self, ctx: StepContext) -> dict:
        desk, pay = self.p["desk"], ctx.payload
        pulled, proposals = [], []
        for job in desk.assigned_jobs(pay["tech_id"]):
            if not rules.assignable(job["job_type"], desk.credentials(pay["tech_id"]), self._today(), desk.exceptions())["allowed"]:
                desk.unassign(job["id"], ctx.idem_key)
                pulled.append(job["id"])
                proposals.append({"job_id": job["id"], "candidates": self._candidates(job["job_type"], pay["tech_id"])})
        self._alert("Technician pulled from jobs: credential expired", tech_id=pay["tech_id"], jobs=pulled)
        self._emit("tech_pulled", tech_id=pay["tech_id"], jobs=pulled)
        return {"pulled": pulled, "proposals": proposals, "_skip": [] if pulled else ["replace_task"]}

    def _candidates(self, job_type: str, not_tech: str) -> list[str]:
        desk = self.p["desk"]
        return [t for t in desk.techs() if t != not_tech and rules.assignable(job_type, desk.credentials(t), self._today(), desk.exceptions())["allowed"]]

    def _exception_apply(self, ctx: StepContext) -> dict:
        self.p["desk"].grant_exception(ctx.payload["credential_id"], ctx.payload.get("reason", ""), ctx.idem_key)
        self._emit("license_exception_granted", credential_id=ctx.payload["credential_id"])
        return {"granted": ctx.payload["credential_id"]}

    def _permit_submit(self, ctx: StepContext) -> dict:
        self.p["desk"].submit_permit(ctx.payload["job_id"], ctx.idem_key)
        self._emit("permit_submitted", job_id=ctx.payload["job_id"])
        return {"submitted": True}

    def _permit_result(self, ctx: StepContext) -> dict:
        desk, pay = self.p["desk"], ctx.payload
        if pay["result"] not in ("inspection_failed", "permit_denied"):
            return {"held": False, "_skip": ["result_task"]}
        desk.link_to_job(pay["job_id"], pay["result"])
        desk.hold_invoice(pay["job_id"], pay["result"])
        self._emit("invoice_held_for_inspection", job_id=pay["job_id"], result=pay["result"])
        return {"held": True}
