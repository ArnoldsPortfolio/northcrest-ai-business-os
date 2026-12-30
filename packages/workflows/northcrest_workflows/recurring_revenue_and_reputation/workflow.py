"""recurring_revenue_and_reputation (W7): maintenance plans, campaigns, and reviews.

One run per event, chosen by `kind`. `eligibility` offers a plan after a completed tune-up or install; `renewal` reminds at 60, 30 and 7 days and stops once
renewed or canceled; `campaign` (seasonal or reactivation) builds a segment from equipment age and last service, holds itself when the schedule is at 90 percent
or more, and needs the campaign gate (and the segment gate when large) before a single text goes out. Every send re-checks, per customer, for a dispute, an open
callback, a stop notice and consent. `review_request` and `review_response` are a private satisfaction check in addition to, never instead of, a public review.
`review_reply` drafts replies; three stars or fewer need approval, and a safety incident, a legal threat or a suspected fake review is a person's decision.
Plan price changes, cancellation exceptions, goodwill credits, discounted offers and ad spend are gates; a customer who moved is a human decision.
"""

from northcrest_workflows.engine import Retry, Step, StepContext, Workflow
from northcrest_workflows.lead_response.ports import ConsentedTexts
from northcrest_workflows.recurring_revenue_and_reputation import kpis, rules, templates

KEY = "recurring_revenue_and_reputation"
DAY = 86400
LADDER = ("owner",)


def _human(key: str, role: str, title: str, sla: float = 8 * 3600) -> Step:
    return Step(key, "human_only", "", role=role, escalate_to=LADDER, timeout_seconds=sla, title=title)


def _gate(key: str, kind: str, approvers: tuple[str, ...] = ("owner", "admin")) -> Step:
    return Step(key, "approval_gate", kind, timeout_seconds=3 * DAY, approvers=approvers)


def _auto(key: str) -> Step:
    return Step(key, "auto", f"rr.{key}", retry=Retry(2))


def _notify(key: str) -> Step:
    return Step(key, "notify", f"rr.{key}", retry=Retry(2))


def _wait(key: str, days: int) -> Step:
    return Step(key, "wait", timeout_seconds=days * DAY)


STEPS = (
    _auto("route"),
    _auto("elig_check"),
    _gate("offer_gate", "plan_offer_or_discount"),
    _notify("offer_send"),
    _auto("enroll_apply"),
    _notify("remind_60"),
    _wait("wait_30", 30),
    _notify("remind_30"),
    _wait("wait_7", 23),
    _notify("remind_7"),
    _auto("campaign_build"),
    _gate("segment_gate", "large_segment"),
    _gate("campaign_gate", "new_campaign"),
    _notify("campaign_send"),
    _auto("timing_propose"),
    _human("timing_task", "admin", "Quiet months ahead: decide whether and when to run a promotion"),
    _notify("review_ask"),
    _auto("review_route"),
    _notify("review_link"),
    _human("recovery_task", "admin", "Customer was not happy: service recovery call, no public review link is sent", 4 * 3600),
    _auto("reply_classify"),
    _human("safety_task", "owner", "Review mentions a safety incident or a legal threat: the owner handles it, nothing is posted", 2 * 3600),
    _auto("fake_report"),
    _human("fake_task", "admin", "Review looks fake or from a competitor: decide whether to submit the drafted platform report"),
    _auto("reply_draft"),
    _gate("reply_gate", "review_reply_3_stars_or_less"),
    _auto("reply_post"),
    _auto("visit_check"),
    _gate("credit_gate", "goodwill_credit"),
    _auto("credit_apply"),
    _auto("move_flag"),
    _human("move_task", "admin", "Customer moved or sold the property: confirm transfer or cancellation of the plan"),
    _gate("cancel_gate", "plan_cancellation_exception"),
    _auto("cancel_apply"),
    _gate("price_gate", "plan_price_change"),
    _auto("price_apply"),
    _gate("ad_gate", "ad_spend_change"),
    _auto("ad_apply"),
    _auto("stop_apply"),
    _auto("report"),
    _auto("finish"),
)
WORKFLOW = Workflow(KEY, "recurring.event", STEPS)
_ALL = tuple(step.key for step in STEPS)
PATHS = {
    "eligibility": ("elig_check", "offer_gate", "offer_send"),
    "enroll": ("enroll_apply",),
    "renewal": ("remind_60", "wait_30", "remind_30", "wait_7", "remind_7"),
    "campaign": ("campaign_build", "segment_gate", "campaign_gate", "campaign_send"),
    "timing": ("timing_propose", "timing_task"),
    "review_request": ("review_ask",),
    "review_response": ("review_route", "review_link", "recovery_task"),
    "review_reply": ("reply_classify", "safety_task", "fake_report", "fake_task", "reply_draft", "reply_gate", "reply_post"),
    "visit_check": ("visit_check", "credit_gate", "credit_apply"),
    "moved": ("move_flag", "move_task"),
    "cancel_exception": ("cancel_gate", "cancel_apply"),
    "price_change": ("price_gate", "price_apply"),
    "ad_spend": ("ad_gate", "ad_apply"),
    "stop": ("stop_apply",),
    "report": ("report",),
}
HUMAN_ONLY_KINDS = ("moved", "timing")
_REPLY_KEEP = {
    "safety_legal": {"reply_classify", "safety_task"},
    "suspect": {"reply_classify", "fake_report", "fake_task"},
    "low": {"reply_classify", "reply_draft", "reply_gate", "reply_post"},
    "high": {"reply_classify", "reply_draft", "reply_post"},
}


class RecurringRevenue:
    def __init__(self, desk, consent, texts, clock, events) -> None:
        self.p = {"desk": desk, "clock": clock, "events": events}
        self._sender = ConsentedTexts(consent, texts)

    def handlers(self) -> dict:
        names = [s.key for s in STEPS if s.type in ("auto", "notify")]
        return {f"rr.{name}": getattr(self, f"_{name}") for name in names}

    def context(self, run: dict) -> dict:
        pay, out = run.get("payload") or {}, run.get("outputs") or {}
        return {
            "kind": pay.get("kind", ""),
            "proposal": out.get("timing_propose", {}),
            "size": out.get("campaign_build", {}).get("size", 0),
            "review": pay.get("text", ""),
        }

    # --- helpers ---------------------------------------------------------------------------------------------------------------

    def _out(self, ctx: StepContext, key: str) -> dict:
        return (ctx.outputs or {}).get(key, {})

    def _emit(self, name: str, **data) -> None:
        self.p["events"].emit(name, data)

    def _today(self):
        return self.p["clock"].now().date()

    def _send(self, customer: dict, body: str, tag: str, ctx: StepContext) -> dict:
        """The only way this workflow texts anyone. Never to a customer in a dispute, with an open callback or who said STOP; consent is checked every time."""
        why = self.p["desk"].excluded(customer["id"])
        if why:
            self._emit("marketing_excluded", customer_id=customer["id"], reason=why, tag=tag)
            return {"sent": False, "reason": why}
        result = self._sender.send(customer["phone"], body, f"{ctx.idem_key}:{tag}:{customer['id']}")
        return {"sent": bool(result.get("sent")), "reason": result.get("reason", "")}

    def _route(self, ctx: StepContext) -> dict:
        kind = ctx.payload.get("kind", "")
        if kind not in PATHS:
            raise ValueError(f"Unknown recurring-revenue event: {kind}")
        keep = set(PATHS[kind]) | {"route", "finish"}
        return {"path": kind, "_skip": [key for key in _ALL if key not in keep]}

    def _finish(self, ctx: StepContext) -> dict:
        return {"path": self._out(ctx, "route").get("path", "")}

    # --- plan offer and enrollment ---------------------------------------------------------------------------------------------

    def _elig_check(self, ctx: StepContext) -> dict:
        desk, pay = self.p["desk"], ctx.payload
        job, cust = desk.job(pay["job_id"]), desk.customer(pay["customer_id"])
        reason = rules.plan_eligible(job, desk.enrolled(cust["id"])) or desk.excluded(cust["id"])
        if reason:
            self._emit("plan_offer_skipped", customer_id=cust["id"], reason=reason)
            return {"eligible": False, "reason": reason, "_skip": ["offer_gate", "offer_send"]}
        return {"eligible": True, "_skip": [] if float(pay.get("discount_pct") or 0) > 0 else ["offer_gate"]}

    def _offer_send(self, ctx: StepContext) -> dict:
        desk, pay = self.p["desk"], ctx.payload
        cust = desk.customer(pay["customer_id"])
        price = rules.money_price(desk.plan_price(), float(pay.get("discount_pct") or 0))
        body = templates.fill(templates.OFFER, cust["name"], desk.plan_link(), price=f"${price:,.2f}")
        self._emit("plan_offered", customer_id=cust["id"], price=price)
        return self._send(cust, body, "offer", ctx)

    def _enroll_apply(self, ctx: StepContext) -> dict:
        pay, desk = ctx.payload, self.p["desk"]
        price = rules.money_price(desk.plan_price(), float(pay.get("discount_pct") or 0))
        plan_id = desk.enroll(pay["customer_id"], price, ctx.idem_key)
        self._emit("plan_enrolled", customer_id=pay["customer_id"], plan_id=plan_id, monthly=price)
        return {"plan_id": plan_id}

    # --- renewal reminders -----------------------------------------------------------------------------------------------------

    def _renew(self, ctx: StepContext, key: str) -> dict:
        plan = self.p["desk"].plan(ctx.payload["plan_id"])
        if plan["status"] != "active" or plan.get("renewed"):
            return {"sent": False, "reason": "not_renewing"}
        body = templates.fill(templates.RENEWALS[key], plan["customer"]["name"], date=plan["renews_on"], price=f"${plan['monthly']:,.2f}")
        self._emit("renewal_reminder", plan_id=plan["id"], step=key)
        return self._send(plan["customer"], body, key, ctx)

    def _remind_60(self, ctx: StepContext) -> dict:
        return self._renew(ctx, "remind_60")

    def _remind_30(self, ctx: StepContext) -> dict:
        return self._renew(ctx, "remind_30")

    def _remind_7(self, ctx: StepContext) -> dict:
        return self._renew(ctx, "remind_7")

    # --- campaigns -------------------------------------------------------------------------------------------------------------

    def _campaign_build(self, ctx: StepContext) -> dict:
        desk, pay = self.p["desk"], ctx.payload
        util = desk.utilization(pay.get("window", ""))
        rest = ["segment_gate", "campaign_gate", "campaign_send"]
        if rules.surge(util):
            self._emit("campaign_held", reason="surge", utilization=util)
            return {"held": True, "reason": "surge", "utilization": util, "_skip": rest}
        purpose = pay.get("purpose", "seasonal")
        ids = rules.build_segment(desk.customers(), purpose, pay.get("season", ""), self._today())
        ids = [i for i in ids if not desk.excluded(i)]
        self._emit("campaign_built", purpose=purpose, size=len(ids))
        skip = [] if len(ids) > rules.SEGMENT_GATE_SIZE else ["segment_gate"]
        return {"held": False, "size": len(ids), "segment": ids, "_skip": skip if ids else rest, "_payload": {"size": len(ids), "segment": ids}}

    def _campaign_send(self, ctx: StepContext) -> dict:
        desk, pay = self.p["desk"], ctx.payload
        template = templates.CAMPAIGNS[pay.get("purpose", "seasonal")]
        sent, skipped = [], []
        for cid in self._out(ctx, "campaign_build")["segment"]:
            cust = desk.customer(cid)
            body = templates.fill(template, cust["name"], desk.booking_link(), equipment=pay.get("equipment", "system"))
            (sent if self._send(cust, body, "campaign", ctx)["sent"] else skipped).append(cid)
        self._emit("campaign_sent", purpose=pay.get("purpose", "seasonal"), sent=sent, skipped=skipped)
        return {"sent": sent, "skipped": skipped}

    def _timing_propose(self, ctx: StepContext) -> dict:
        months = rules.quiet_months(self.p["desk"].monthly_volume())
        self._emit("campaign_timing_proposed", months=months)
        return {"quiet_months": months}

    # --- reviews ---------------------------------------------------------------------------------------------------------------

    def _review_ask(self, ctx: StepContext) -> dict:
        desk, pay = self.p["desk"], ctx.payload
        if not desk.invoice_paid(pay["job_id"]):
            return {"sent": False, "reason": "unpaid"}
        cust = desk.customer(pay["customer_id"])
        self._emit("review_precheck_sent", customer_id=cust["id"])
        return self._send(cust, templates.fill(templates.PRECHECK, cust["name"]), "precheck", ctx)

    def _review_route(self, ctx: StepContext) -> dict:
        score = rules.parse_score(ctx.payload.get("text", ""))
        if score is None:
            return {"score": None, "_skip": ["review_link", "recovery_task"]}
        if score >= 4:
            return {"score": score, "_skip": ["recovery_task"]}
        self._emit("service_recovery_opened", customer_id=ctx.payload["customer_id"], score=score)
        return {"score": score, "_skip": ["review_link"]}

    def _review_link(self, ctx: StepContext) -> dict:
        cust = self.p["desk"].customer(ctx.payload["customer_id"])
        self._emit("review_link_sent", customer_id=cust["id"])
        return self._send(cust, templates.fill(templates.REVIEW_LINK, cust["name"], self.p["desk"].review_link()), "review_link", ctx)

    def _reply_classify(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        known = self.p["desk"].known_reviewer(pay.get("reviewer", ""))
        cls = rules.classify_review(int(pay["stars"]), pay.get("text", ""), known)
        self._emit("review_classified", review_id=pay["review_id"], cls=cls)
        keep = _REPLY_KEEP[cls]
        return {"cls": cls, "_skip": [k for k in PATHS["review_reply"] if k not in keep]}

    def _fake_report(self, ctx: StepContext) -> dict:
        """Drafts the report for the platform. Submitting it is the person's call."""
        pay = ctx.payload
        self.p["desk"].draft_report(pay["review_id"], "possible fake or competitor review", ctx.idem_key)
        self._emit("platform_report_drafted", review_id=pay["review_id"])
        return {"drafted": True}

    def _reply_draft(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        template = templates.REPLY_HIGH if self._out(ctx, "reply_classify")["cls"] == "high" else templates.REPLY_LOW
        draft = templates.fill(template, pay.get("reviewer", ""))
        return {"draft": draft}

    def _reply_post(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        self.p["desk"].post_reply(pay["review_id"], self._out(ctx, "reply_draft")["draft"], ctx.idem_key)
        self._emit("review_reply_posted", review_id=pay["review_id"])
        return {"posted": True}

    # --- plan visits, moves, exceptions ----------------------------------------------------------------------------------------

    def _visit_check(self, ctx: StepContext) -> dict:
        desk, plan = self.p["desk"], self.p["desk"].plan(ctx.payload["plan_id"])
        if not rules.visit_overdue(plan, self._today()):
            return {"overdue": False, "_skip": ["credit_gate", "credit_apply"]}
        slot = desk.propose_visit(plan["id"], ctx.idem_key)
        body = templates.fill(templates.VISIT_PROPOSAL, plan["customer"]["name"], date=slot)
        self._emit("plan_visit_overdue", plan_id=plan["id"], proposed=slot)
        return {"overdue": True, "proposed": slot, **self._send(plan["customer"], body, "visit", ctx)}

    def _credit_apply(self, ctx: StepContext) -> dict:
        amount = float(ctx.payload["goodwill"])
        self.p["desk"].plan_credit(ctx.payload["plan_id"], amount, ctx.idem_key)
        self._emit("goodwill_credit_applied", plan_id=ctx.payload["plan_id"], amount=amount)
        return {"credited": amount}

    def _move_flag(self, ctx: StepContext) -> dict:
        self.p["desk"].hold_plan(ctx.payload["plan_id"], "customer moved or sold property")
        self._emit("plan_hold_for_move", plan_id=ctx.payload["plan_id"])
        return {"held": True}

    def _cancel_apply(self, ctx: StepContext) -> dict:
        self.p["desk"].cancel_plan(ctx.payload["plan_id"], ctx.payload.get("reason", ""), ctx.idem_key)
        self._emit("plan_cancelled_by_exception", plan_id=ctx.payload["plan_id"])
        return {"cancelled": True}

    def _price_apply(self, ctx: StepContext) -> dict:
        self.p["desk"].set_plan_price(float(ctx.payload["new_price"]), ctx.idem_key)
        self._emit("plan_price_changed", price=float(ctx.payload["new_price"]))
        return {"price": float(ctx.payload["new_price"])}

    def _ad_apply(self, ctx: StepContext) -> dict:
        self.p["desk"].set_ad_spend(float(ctx.payload["monthly"]), ctx.idem_key)
        self._emit("ad_spend_changed", monthly=float(ctx.payload["monthly"]))
        return {"monthly": float(ctx.payload["monthly"])}

    # --- stop and report -------------------------------------------------------------------------------------------------------

    def _stop_apply(self, ctx: StepContext) -> dict:
        """STOP: suppress the customer in every channel right away, so a campaign already approved skips them."""
        self.p["desk"].suppress_all(ctx.payload["customer_id"])
        self._emit("customer_suppressed_all_channels", customer_id=ctx.payload["customer_id"])
        return {"suppressed": True}

    def _report(self, ctx: StepContext) -> dict:
        out = kpis.plan_report(self.p["desk"].plans())
        self._emit("plan_report", **out)
        return out
