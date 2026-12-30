"""estimate_and_pricing (W5): from job notes to a priced, approved, sent and followed-up estimate, and everything that happens to it afterwards.

One run per event, chosen by `kind`. `build` prices good, better and best from the versioned price book, checks margin against the floor, and holds the
estimate behind whichever gates apply (send amount, discount, margin, financing, custom lines, extended validity, coverage review) before it goes out by
template with a deposit link. Follow-ups at day 1, 3, 7 and 14 and the expiry are `wait` steps in the same run and stop as soon as the estimate is decided.
Other kinds: customer_message (competitor, discount ask, or an approval attempt), discount_request, revise, cost_change, cancel,
financing_denied, pricebook_edit. Nothing ever raises a price on its own: every change is a new version a person approved.
Text goes only through ConsentedTexts and never to a suppressed customer.
"""

from datetime import timedelta

from northcrest_workflows.engine import Retry, Step, StepContext, Workflow
from northcrest_workflows.estimate_and_pricing import pricebook, rules, templates
from northcrest_workflows.lead_response.ports import ConsentedTexts

KEY = "estimate_and_pricing"
DAY = 86400
LADDER = ("owner",)


def _human(key: str, role: str, title: str, sla: float = 8 * 3600) -> Step:
    return Step(key, "human_only", "", role=role, escalate_to=LADDER, timeout_seconds=sla, title=title)


def _gate(key: str, kind: str, approvers: tuple[str, ...] = ("owner", "admin")) -> Step:
    return Step(key, "approval_gate", kind, timeout_seconds=3 * DAY, approvers=approvers)


def _auto(key: str, retry: int = 2) -> Step:
    return Step(key, "auto", f"ep.{key}", retry=Retry(retry))


def _notify(key: str) -> Step:
    return Step(key, "notify", f"ep.{key}", retry=Retry(2))


STEPS = (
    _auto("route"),
    # build
    _auto("prefill"),
    _human("estimator_task", "admin", "Nothing in the price book matches: build this estimate by hand"),
    _auto("build_options"),
    _human("coverage_task", "admin", "Insurance or warranty coverage: review the split billing"),
    _gate("send_gate", "estimate_send_over_threshold"),
    _gate("discount_gate", "estimate_discount"),
    _gate("margin_gate", "margin_below_floor"),
    _gate("financing_gate", "financing_offer"),
    _gate("custom_gate", "custom_line_items"),
    _gate("validity_gate", "extended_validity"),
    _notify("send_estimate"),
    Step("wait_d1", "wait", timeout_seconds=1 * DAY),
    _notify("follow_d1"),
    Step("wait_d3", "wait", timeout_seconds=2 * DAY),
    _notify("follow_d3"),
    Step("wait_d7", "wait", timeout_seconds=4 * DAY),
    _notify("follow_d7"),
    Step("wait_d14", "wait", timeout_seconds=7 * DAY),
    _notify("follow_d14"),
    Step("wait_expiry", "wait", timeout_seconds=16 * DAY),
    _auto("expire"),
    # commercial bid
    _auto("materials_list"),
    _human("bid_task", "admin", "Commercial or multi-unit bid with permits: a human estimator prices this", 24 * 3600),
    # customer message
    _auto("reply_check"),
    _notify("reply_ask"),
    _auto("accept_apply"),
    _notify("accept_notice"),
    _human("competitor_task", "admin", "Customer is comparing quotes: a salesperson responds, nothing is automatic", 4 * 3600),
    # discount
    _auto("discount_log"),
    _human("discount_task", "admin", "Customer asked for a discount: decide the amount and log it", 8 * 3600),
    _gate("discount_request_gate", "estimate_discount"),
    _auto("discount_apply"),
    # revision and cost change
    _auto("supersede"),
    _gate("revise_gate", "estimate_revision"),
    _notify("send_revision"),
    _auto("cost_check"),
    _gate("requote_gate", "requote_after_cost_change"),
    _auto("requote_apply"),
    # cancel and refund
    _auto("cancel_apply"),
    _gate("refund_gate", "deposit_refund"),
    _auto("refund_apply"),
    # financing denial
    _notify("financing_notice"),
    _human("financing_task", "admin", "Financing was denied: call the customer about other options", 8 * 3600),
    # price book
    _gate("pricebook_gate", "pricebook_edit", ("owner",)),
    _auto("pricebook_apply"),
    _auto("finish"),
)
WORKFLOW = Workflow(KEY, "estimate.event", STEPS)
_ALL = tuple(step.key for step in STEPS)
_BUILD = (
    "prefill",
    "estimator_task",
    "build_options",
    "coverage_task",
    "send_gate",
    "discount_gate",
    "margin_gate",
    "financing_gate",
    "custom_gate",
    "validity_gate",
    "send_estimate",
)
_CADENCE = ("wait_d1", "follow_d1", "wait_d3", "follow_d3", "wait_d7", "follow_d7", "wait_d14", "follow_d14", "wait_expiry", "expire")
PATHS = {
    "build": (*_BUILD, *_CADENCE),
    "commercial": ("materials_list", "bid_task"),
    "reply": ("reply_check", "reply_ask", "accept_apply", "accept_notice"),
    "competitor": ("competitor_task",),
    "discount": ("discount_log", "discount_task", "discount_request_gate", "discount_apply"),
    "revise": ("supersede", "revise_gate", "send_revision"),
    "cost_change": ("cost_check", "requote_gate", "requote_apply"),
    "cancel": ("cancel_apply", "refund_gate", "refund_apply"),
    "financing_denied": ("financing_notice", "financing_task"),
    "pricebook_edit": ("pricebook_gate", "pricebook_apply"),
}
_GATE_STEPS = {"send_gate", "discount_gate", "margin_gate", "financing_gate", "custom_gate", "validity_gate"}
_FOLLOWS = {"follow_d1": templates.FOLLOW_1, "follow_d3": templates.FOLLOW_3, "follow_d7": templates.FOLLOW_7, "follow_d14": templates.FOLLOW_14}


class EstimateAndPricing:
    def __init__(self, desk, consent, texts, clock, events) -> None:
        self.p = {"desk": desk, "clock": clock, "events": events}
        self._sender = ConsentedTexts(consent, texts)

    def handlers(self) -> dict:
        names = [s.key for s in STEPS if s.type in ("auto", "notify")]
        return {f"ep.{name}": getattr(self, f"_{name}") for name in names}

    def context(self, run: dict) -> dict:
        pay, out = run.get("payload") or {}, run.get("outputs") or {}
        built = out.get("build_options", {})
        return {
            "estimate_id": pay.get("estimate_id") or built.get("estimate_id", ""),
            "kind": pay.get("kind", "build"),
            "options": built.get("summary", []),
            "gates": built.get("gates", []),
            "text": pay.get("text", ""),
        }

    def expire_due(self) -> int:
        """Sweeper: marks every open estimate past its date as expired. The run's own expiry step covers one estimate; this catches extended validity."""
        now, count = self.p["clock"].now(), 0
        for est in self.p["desk"].open_estimates():
            if now.isoformat() >= est["valid_until"]:
                self.p["desk"].set_status(est["id"], "expired")
                self.p["events"].emit("estimate_expired", {"estimate_id": est["id"]})
                count += 1
        return count

    # --- helpers ---------------------------------------------------------------------------------------------------------------

    def _out(self, ctx: StepContext, key: str) -> dict:
        return (ctx.outputs or {}).get(key, {})

    def _est(self, ctx: StepContext) -> dict:
        return self.p["desk"].estimate(
            ctx.payload.get("estimate_id") or self._out(ctx, "build_options").get("estimate_id") or self._out(ctx, "supersede").get("estimate_id")
        )

    def _emit(self, name: str, **data) -> None:
        self.p["events"].emit(name, data)

    def _send(self, est: dict, body: str, tag: str, ctx: StepContext) -> dict:
        """The only way this workflow texts a customer: not to a suppressed customer, and only with consent."""
        who = est["customer"]
        if self.p["desk"].suppressed(who["id"]):
            return {"sent": False, "reason": "suppressed"}
        result = self._sender.send(who["phone"], body, f"{ctx.idem_key}:{tag}")
        return {"sent": bool(result.get("sent")), "reason": result.get("reason", "")}

    def _selected(self, est: dict) -> dict:
        return next(o for o in est["options"] if o["tier"] == est["selected_tier"])

    # --- routing ---------------------------------------------------------------------------------------------------------------

    def _route(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        kind = pay.get("kind", "build")
        path = self._path(kind, pay)
        keep = set(PATHS[path]) | {"route", "finish"}
        return {"path": path, "_skip": [key for key in _ALL if key not in keep]}

    @staticmethod
    def _path(kind: str, pay: dict) -> str:
        if kind == "customer_message":
            seen = rules.classify_message(pay.get("text", ""))
            return {"competitor": "competitor", "discount": "discount"}.get(seen, "reply")
        if kind == "discount_request":
            return "discount"
        if kind == "build" and (pay.get("commercial") or int(pay.get("units") or 1) > 1) and pay.get("permit_required"):
            return "commercial"
        if kind not in PATHS:
            raise ValueError(f"Unknown estimate event: {kind}")
        return kind

    def _finish(self, ctx: StepContext) -> dict:
        self._emit("estimate_flow_finished", run_id=ctx.run_id, path=self._out(ctx, "route").get("path", ""))
        return {"path": self._out(ctx, "route").get("path", "")}

    # --- build -----------------------------------------------------------------------------------------------------------------

    def _prefill(self, ctx: StepContext) -> dict:
        book, pay = self.p["desk"].book(), ctx.payload
        notes = self.p["desk"].job_notes(pay["job_id"])
        code = pay.get("task") or pricebook.match_task(book, notes)
        rest = [k for k in (*_BUILD[2:], *_CADENCE)]
        return {"task": code, "notes": notes, "book_version": book["version"], "_skip": rest if not code else ["estimator_task"]}

    def _build_options(self, ctx: StepContext) -> dict:
        desk, pay = self.p["desk"], ctx.payload
        book, who = desk.book(), desk.customer(pay["customer_id"])
        code = self._out(ctx, "prefill")["task"]
        customs = [pricebook.custom_line(c["desc"], c["amount"], c["cost"]) for c in pay.get("custom_lines", [])]
        taxable = not who.get("tax_cert")
        opts = [pricebook.with_custom(o, customs) if customs else o for o in pricebook.options(book, code, float(pay.get("discount_pct") or 0), taxable)]
        days = int(pay.get("validity_days") or book["default_validity_days"])
        if days > book["max_validity_days"]:
            raise ValueError(f"validity cannot exceed {book['max_validity_days']} days")
        gates = self._gates(pay, book, opts, customs, days)
        valid_until = (self.p["clock"].now() + timedelta(days=days)).isoformat()
        record = {
            "job_id": pay["job_id"],
            "customer": who,
            "task": code,
            "options": opts,
            "selected_tier": "better",
            "valid_until": valid_until,
            "book_version": book["version"],
        }
        record |= {"discount_pct": float(pay.get("discount_pct") or 0), "tech": pay.get("tech", ""), "status": "awaiting_approval" if gates else "draft"}
        est_id = desk.create_estimate(record, ctx.idem_key)
        summary = [{"tier": o["tier"], "total": o["total"], "margin": o["margin"]} for o in opts]
        skip = [g for g in _GATE_STEPS if g not in gates] + ([] if pay.get("coverage") else ["coverage_task"])
        self._emit("estimate_built", estimate_id=est_id, gates=sorted(gates), task=code)
        out = {
            "estimate_id": est_id,
            "summary": summary,
            "gates": sorted(gates),
            "valid_until": valid_until,
            "tax_cert_missing": bool(pay.get("tax_exempt_claimed")) and taxable,
        }
        return {**out, "_skip": skip, "_payload": {"estimate_id": est_id, "summary": summary, "gates": sorted(gates)}}

    @staticmethod
    def _gates(pay: dict, book: dict, opts: list[dict], customs: list[dict], days: int) -> set[str]:
        gates: set[str] = set()
        checks = (
            ("send_gate", max(o["total"] for o in opts) > book["send_gate_amount"]),
            ("discount_gate", float(pay.get("discount_pct") or 0) > 0),
            ("margin_gate", bool(pricebook.below_floor(book, opts))),
            ("financing_gate", bool(pay.get("financing_offered"))),
            ("custom_gate", bool(customs)),
            ("validity_gate", days > book["default_validity_days"]),
        )
        gates |= {name for name, on in checks if on}
        return gates

    def _send_estimate(self, ctx: StepContext) -> dict:
        desk, est = self.p["desk"], self._est(ctx)
        total = self._selected(est)["total"]
        book = desk.book()
        deposit = desk.deposit_link(est["id"], pricebook.money(total * book["deposit_pct"])) if total >= book["deposit_min_total"] else None
        link = desk.link(est["id"])
        desk.update_estimate(est["id"], {"status": "sent", "deposit": deposit, "link": link, "sent_at": self.p["clock"].now().isoformat()})
        body = templates.fill(templates.SEND, est["customer"]["name"], link, est["valid_until"][:10])
        result = self._send(est, body, "send", ctx)
        self._emit("estimate_sent", estimate_id=est["id"], total=total, text_sent=result["sent"])
        return {**result, "deposit": deposit, "link": link}

    def _follow(self, ctx: StepContext, key: str) -> dict:
        est = self._est(ctx)
        if est["status"] not in rules.OPEN_STATUSES:
            return {"sent": False, "reason": est["status"]}
        body = templates.fill(_FOLLOWS[key], est["customer"]["name"], est["link"], est["valid_until"][:10])
        self._emit("estimate_followup", estimate_id=est["id"], step=key)
        return self._send(est, body, key, ctx)

    def _follow_d1(self, ctx: StepContext) -> dict:
        return self._follow(ctx, "follow_d1")

    def _follow_d3(self, ctx: StepContext) -> dict:
        return self._follow(ctx, "follow_d3")

    def _follow_d7(self, ctx: StepContext) -> dict:
        return self._follow(ctx, "follow_d7")

    def _follow_d14(self, ctx: StepContext) -> dict:
        return self._follow(ctx, "follow_d14")

    def _expire(self, ctx: StepContext) -> dict:
        est = self._est(ctx)
        if est["status"] in rules.OPEN_STATUSES and self.p["clock"].now().isoformat() >= est["valid_until"]:
            self.p["desk"].set_status(est["id"], "expired")
            self._emit("estimate_expired", estimate_id=est["id"])
            return {"expired": True}
        return {"expired": False}

    # --- commercial bid --------------------------------------------------------------------------------------------------------

    def _materials_list(self, ctx: StepContext) -> dict:
        """Parts and quantities only. No prices, no labor, nothing sent: a human estimator prices a permitted commercial bid."""
        book = self.p["desk"].book()
        items: dict[str, int] = {}
        for code in ctx.payload.get("tasks", []):
            for part in book["tasks"].get(code, {"parts": {}})["parts"].get("better", []):
                items[part["sku"]] = items.get(part["sku"], 0) + part["qty"]
        listing = [{"sku": sku, "qty": qty} for sku, qty in sorted(items.items())]
        self._emit("materials_list_assembled", job_id=ctx.payload.get("job_id", ""), items=len(listing))
        return {"items": listing}

    # --- customer message ------------------------------------------------------------------------------------------------------

    def _reply_check(self, ctx: StepContext) -> dict:
        est, text = self._est(ctx), ctx.payload.get("text", "")
        if est["status"] not in rules.OPEN_STATUSES:
            return {"action": "ignored", "_skip": ["reply_ask", "accept_apply", "accept_notice"]}
        tier = next((o["tier"] for o in est["options"] if rules.explicit_approval(text, o["total"])), "")
        if tier:
            return {"action": "accept", "tier": tier, "_skip": ["reply_ask"]}
        if rules.YES.search(text) or text.strip().lower() in ("ok", "okay", "sure", "yep"):
            return {"action": "ask", "_skip": ["accept_apply", "accept_notice"]}
        return {"action": "none", "_skip": ["reply_ask", "accept_apply", "accept_notice"]}

    def _reply_ask(self, ctx: StepContext) -> dict:
        est = self._est(ctx)
        body = templates.fill(templates.CONFIRM_TOTAL, est["customer"]["name"], total=rules.money_text(self._selected(est)["total"]))
        self._emit("approval_unclear", estimate_id=est["id"])
        return self._send(est, body, "ask", ctx)

    def _accept_apply(self, ctx: StepContext) -> dict:
        tier = self._out(ctx, "reply_check")["tier"]
        est = self._est(ctx)
        self.p["desk"].accept(est["id"], tier, ctx.payload.get("text", ""), ctx.idem_key)
        self._emit("estimate_won", estimate_id=est["id"], tier=tier)
        return {"accepted": True, "tier": tier}

    def _accept_notice(self, ctx: StepContext) -> dict:
        est = self._est(ctx)
        tier = self._out(ctx, "reply_check")["tier"]
        total = next(o["total"] for o in est["options"] if o["tier"] == tier)
        return self._send(est, templates.fill(templates.ACCEPTED, est["customer"]["name"], total=rules.money_text(total)), "accepted", ctx)

    # --- discount --------------------------------------------------------------------------------------------------------------

    def _discount_log(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        pct = float(pay.get("discount_pct") or 0)
        self.p["desk"].log_discount_request(pay.get("estimate_id", ""), pct, pay.get("requested_by", "customer"), pay.get("text", ""), ctx.idem_key)
        self._emit("discount_requested", estimate_id=pay.get("estimate_id", ""), pct=pct, by=pay.get("requested_by", "customer"))
        return {"logged": True, "pct": pct, "_skip": ["discount_task"] if pct else ["discount_request_gate", "discount_apply"]}

    def _discount_apply(self, ctx: StepContext) -> dict:
        pct = float(ctx.payload.get("discount_pct") or 0)
        est = self._est(ctx)
        new_id = self.p["desk"].revise(est["id"], {"discount_pct": pct}, self.p["desk"].book(), ctx.idem_key)
        self._emit("estimate_discount_applied", estimate_id=new_id, pct=pct, supersedes=est["id"])
        return {"estimate_id": new_id}

    # --- revision and cost change ----------------------------------------------------------------------------------------------

    def _supersede(self, ctx: StepContext) -> dict:
        est, desk = self._est(ctx), self.p["desk"]
        changes = {"discount_pct": float(ctx.payload.get("discount_pct", est.get("discount_pct", 0)))}
        if est["status"] == "opened":  # the customer has seen it: a new version, and the old one is kept and marked superseded
            new_id = desk.revise(est["id"], changes, desk.book(), ctx.idem_key)
            self._emit("estimate_superseded", old=est["id"], new=new_id)
            return {"estimate_id": new_id, "new_version": True, "_payload": {"estimate_id": new_id}}
        desk.revise_in_place(est["id"], changes, desk.book(), ctx.idem_key)
        return {"estimate_id": est["id"], "new_version": False}

    def _send_revision(self, ctx: StepContext) -> dict:
        est = self._est(ctx)
        link = self.p["desk"].link(est["id"])
        self.p["desk"].update_estimate(est["id"], {"status": "sent", "link": link})
        return self._send(est, templates.fill(templates.SEND, est["customer"]["name"], link, est["valid_until"][:10]), "revision", ctx)

    def _cost_check(self, ctx: StepContext) -> dict:
        est, desk = self._est(ctx), self.p["desk"]
        fresh = pricebook.options(desk.book(), est["task"], est.get("discount_pct", 0), not est["customer"].get("tax_cert"))
        changes = {o["tier"]: {"old": old["total"], "new": o["total"]} for o, old in zip(fresh, est["options"], strict=True) if o["total"] != old["total"]}
        if not changes:
            return {"changed": False, "_skip": ["requote_gate", "requote_apply"]}
        self._emit("cost_change_flagged", estimate_id=est["id"], tiers=sorted(changes))
        return {"changed": True, "changes": changes, "_payload": {"requote": changes}}

    def _requote_apply(self, ctx: StepContext) -> dict:
        est, desk = self._est(ctx), self.p["desk"]
        new_id = desk.revise(est["id"], {"discount_pct": est.get("discount_pct", 0), "draft": True}, desk.book(), ctx.idem_key)
        self._emit("requote_created", estimate_id=new_id, supersedes=est["id"])
        return {"estimate_id": new_id}

    # --- cancel, financing, price book -----------------------------------------------------------------------------------------

    def _cancel_apply(self, ctx: StepContext) -> dict:
        est = self._est(ctx)
        paid = bool((est.get("deposit") or {}).get("paid"))
        self.p["desk"].set_status(est["id"], "canceled")
        self._emit("estimate_canceled", estimate_id=est["id"], deposit_paid=paid)
        return {"canceled": True, "deposit_paid": paid, "_skip": [] if paid else ["refund_gate", "refund_apply"]}

    def _refund_apply(self, ctx: StepContext) -> dict:
        est = self._est(ctx)
        amount = est["deposit"]["amount"]
        self.p["desk"].refund(est["id"], amount, ctx.idem_key)
        self._emit("deposit_refunded", estimate_id=est["id"], amount=amount)
        return {"refunded": amount}

    def _financing_notice(self, ctx: StepContext) -> dict:
        est = self._est(ctx)
        self._emit("financing_denied", estimate_id=est["id"])
        return self._send(est, templates.fill(templates.FINANCING_DENIED, est["customer"]["name"]), "financing", ctx)

    def _pricebook_apply(self, ctx: StepContext) -> dict:
        desk = self.p["desk"]
        new = pricebook.edit(desk.book(), ctx.payload.get("changes", {}), "owner")  # the gate only lets an owner through
        desk.save_book(new, ctx.idem_key)
        self._emit("pricebook_edited", version=new["version"])
        return {"version": new["version"]}
