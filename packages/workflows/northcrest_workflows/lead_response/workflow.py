"""lead_response (W1): the first minutes after someone reaches the company, by call, web form, text or chat.

Steps run in the order below. `triage` decides the path and skips the steps that do not apply, so every path is visible in the audit log.
Only fixed templates are ever sent automatically, and only through ConsentedTexts. People take over for emergencies, repeat or warranty
calls, callbacks, and anything an approval gate holds.
"""

import re
from datetime import datetime, timedelta

from northcrest_harness.gates import ConsentGate
from northcrest_workflows.engine import Retry, Step, StepContext, Workflow
from northcrest_workflows.lead_response import rules, templates
from northcrest_workflows.lead_response.ports import ConsentedTexts

KEY = "lead_response"
ESCALATE = ("admin", "owner")
STEPS = (
    Step("intake", "auto", "lr.intake", retry=Retry(2)),
    Step("transcribe", "auto", "lr.transcribe"),
    Step("triage", "auto", "lr.triage"),
    Step("page_oncall", "notify", "lr.page_oncall"),
    Step("emergency_text", "notify", "lr.emergency_text"),
    Step(
        "emergency_task",
        "human_only",
        "",
        role="dispatcher",
        escalate_to=ESCALATE,
        timeout_seconds=rules.SLA_SECONDS["P1"],
        title="EMERGENCY: call the customer now",
    ),
    Step("close_spam", "auto", "lr.close_spam"),
    Step("close_other", "auto", "lr.close_other"),
    Step("block_gate", "approval_gate", "blocklist_add", timeout_seconds=7 * 86400),
    Step("block_apply", "auto", "lr.block_apply"),
    Step("referral_gate", "approval_gate", "named_partner_referral", timeout_seconds=7 * 86400),
    Step("decline_text", "notify", "lr.decline_text"),
    Step("link_job", "auto", "lr.link_job"),
    Step("job_task", "human_only", "", role="admin", escalate_to=("owner",), timeout_seconds=3600, title="Repeat or warranty caller: route to the job"),
    Step("office_flag", "auto", "lr.office_flag"),
    Step("authorization_flag", "auto", "lr.authorization_flag"),
    Step("text_back", "notify", "lr.text_back"),
    Step("draft_gate", "approval_gate", "outbound_free_text", timeout_seconds=86400),
    Step("send_draft", "notify", "lr.send_draft"),
    *(
        Step(
            f"callback_{p.lower()}",
            "human_only",
            "",
            role="dispatcher",
            escalate_to=ESCALATE[: 2 if p in ("P1", "P2") else 1],
            timeout_seconds=sla,
            title=f"Call back ({p})",
        )
        for p, sla in rules.SLA_SECONDS.items()
    ),
    Step("finish", "auto", "lr.finish"),
)
WORKFLOW = Workflow(KEY, "lead.inbound", STEPS)
_ALL = tuple(step.key for step in STEPS)
_KEEP = {
    "emergency": {"page_oncall", "emergency_text", "emergency_task"},
    "spam": {"close_spam"},
    "close": {"close_other"},
    "decline": {"decline_text"},
    "repeat": {"link_job", "job_task"},
    "normal": {"text_back"},
}
_ALWAYS = {"intake", "transcribe", "triage", "finish"}


def _digits(value) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())


_ABBR = {"street": "st", "avenue": "ave", "road": "rd", "drive": "dr", "lane": "ln", "boulevard": "blvd", "court": "ct", "apartment": "apt", "suite": "ste"}


def address_key(address: str) -> str:
    """The same place written two ways gives the same key."""
    words = re.sub(r"[^a-z0-9 ]", " ", str(address or "").lower()).split()
    return " ".join(_ABBR.get(word, word) for word in words)


class LeadResponse:
    def __init__(self, leads, consent, texts, pager, service, clock, transcriber, events, llm=None) -> None:
        self.p = {"leads": leads, "service": service, "clock": clock, "transcriber": transcriber, "events": events, "pager": pager}
        self._consent, self._sender, self._llm = consent, ConsentedTexts(consent, texts), llm

    def handlers(self) -> dict:
        names = (
            "intake transcribe triage page_oncall emergency_text close_spam close_other block_apply decline_text link_job office_flag "
            "authorization_flag text_back send_draft finish"
        ).split()
        return {f"lr.{name}": getattr(self, f"_{name}") for name in names}

    def restore(self, lead_id: str, user_id: str) -> None:
        """A person undoes an automatic spam or wrong-number close."""
        self.p["leads"].restore(lead_id)
        self.p["events"].emit("lead_restored", {"lead_id": lead_id, "by": user_id})

    def context(self, run: dict) -> dict:
        """What the callback task shows: who, what they said, and whether texting is allowed."""
        payload, out = run.get("payload") or {}, run.get("outputs") or {}
        return {
            "customer": {"name": payload.get("name", ""), "phone": payload.get("phone", ""), "address": payload.get("address", "")},
            "message": payload.get("message", ""),
            "channel": payload.get("channel", ""),
            "triage": {k: out.get("triage", {}).get(k) for k in ("intent", "priority", "reasons", "path")},
            "contact_mode": "phone_callback_only" if self._texting(payload) != "ok" else "text_or_call",
            "flags": out.get("triage", {}).get("flags", []),
        }

    # --- helpers ---------------------------------------------------------------------------------------------------------------

    def _texting(self, payload: dict) -> str:
        if ConsentGate().evaluate({"text": payload.get("message", ""), "sms_consent": True, "phone": "x"}) == "block":
            return "stop"
        return self._consent.status(_digits(payload.get("phone")))

    def _text(self, ctx: StepContext) -> str:
        return str((ctx.outputs or {}).get("transcribe", {}).get("text") or ctx.payload.get("message") or "")

    def _lead(self, ctx: StepContext) -> dict:
        return (ctx.outputs or {}).get("intake", {})

    def _skip(self, path: str, extra: set[str]) -> list[str]:
        keep = _KEEP.get(path, set()) | extra | _ALWAYS
        return [key for key in _ALL if key not in keep]

    # --- steps -----------------------------------------------------------------------------------------------------------------

    def _intake(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        phone, key = _digits(pay.get("phone")), address_key(pay.get("address", ""))
        recent = self.p["leads"].recent_for(phone, key, 10)
        lead = self.p["leads"].upsert(
            {"name": pay.get("name", ""), "phone": phone, "email": pay.get("email", ""), "address": pay.get("address", ""), "address_key": key},
            pay.get("source") or pay.get("channel", ""),
        )
        events = self.p["events"]
        events.emit("lead_source", {"lead_id": lead["lead_id"], "source": pay.get("source", ""), "channel": pay.get("channel", "")})
        if pay.get("channel") == "call" and pay.get("call_status") in ("answered", "missed", "voicemail"):
            events.emit("call_answered" if pay["call_status"] == "answered" else "call_missed", {"lead_id": lead["lead_id"]})
        out = {"lead_id": lead["lead_id"], "contact_id": lead["contact_id"], "created": lead["created"], "address_key": key, "phone": phone}
        if recent and recent.get("lead_id") == lead["lead_id"]:
            events.emit("lead_merged", {"lead_id": lead["lead_id"], "channel": pay.get("channel", "")})
            out["merged"] = True
            if recent.get("responded"):
                out["_skip"] = [k for k in _ALL if k not in _ALWAYS]
        return out

    def _transcribe(self, ctx: StepContext) -> dict:
        pay = ctx.payload
        text = str(pay.get("message") or "")
        if pay.get("channel") == "call" and pay.get("call_status") == "voicemail" and not text and pay.get("recording"):
            text = self.p["transcriber"].transcribe(pay["recording"])
        return {"text": text, "_payload": {"message": text}} if text and not pay.get("message") else {"text": text}

    def _triage(self, ctx: StepContext) -> dict:
        lead, pay = self._lead(ctx), ctx.payload
        if lead.get("merged") and lead.get("_skip"):  # the same person already got their one response through another channel
            return {"path": "merged"}
        found = rules.classify(self._text(ctx), self._llm)
        svc, desk = self.p["service"], self.p["leads"]
        job = desk.open_job(lead["contact_id"])
        flags = [
            name
            for name, on in (("commercial", found.commercial), ("unpaid_balance", desk.has_unpaid_balance(lead["contact_id"])), ("abusive", found.abusive))
            if on
        ]
        out_of_area = bool(pay.get("address") or pay.get("postal_code")) and not svc.covers(pay.get("address", ""), pay.get("postal_code", ""))
        unsupported = bool(pay.get("service")) and not svc.supports(pay["service"])
        path = self._path(found, bool(job) or found.warranty_words, out_of_area or unsupported)
        partners = svc.partners() if path == "decline" else []
        skip = self._skip(path, self._extras(path, found, flags, partners, bool(pay.get("draft_message"))))
        return {
            "path": path,
            "intent": found.intent,
            "priority": found.priority,
            "reasons": list(found.reasons),
            "flags": flags,
            "partners": partners,
            "job_id": (job or {}).get("job_id", ""),
            "_skip": skip,
            "_payload": {"partners": partners, "phone": lead["phone"]},
        }

    @staticmethod
    def _extras(path: str, found: rules.Triage, flags: list[str], partners: list[str], draft: bool) -> set[str]:
        """The optional steps that stay switched on for this path."""
        extra: set[str] = set()
        if path == "close" and found.abusive:
            extra |= {"block_gate", "block_apply"}
        if path == "decline" and partners:
            extra.add("referral_gate")
        if path in ("normal", "repeat"):
            extra |= {"office_flag"} if "unpaid_balance" in flags else set()
            extra |= {"authorization_flag"} if "commercial" in flags else set()
        if path == "normal":
            extra.add(f"callback_{found.priority.lower()}")
            extra |= {"draft_gate", "send_draft"} if draft else set()
        return extra

    @staticmethod
    def _path(found: rules.Triage, repeat: bool, decline: bool) -> str:
        if found.intent == "emergency":
            return "emergency"
        if found.intent == "vendor_spam":
            return "spam"
        if found.intent == "wrong_number" or found.abusive:
            return "close"
        if repeat:
            return "repeat"
        return "decline" if decline else "normal"

    def _page_oncall(self, ctx: StepContext) -> dict:
        self.p["pager"].page(
            {
                "reason": (ctx.outputs or {}).get("triage", {}).get("reasons", []),
                "customer": ctx.payload.get("name", ""),
                "phone": ctx.payload.get("phone", ""),
                "address": ctx.payload.get("address", ""),
                "message": self._text(ctx),
                "channel": ctx.payload.get("channel", ""),
            }
        )
        self.p["events"].emit("emergency_paged", {"run_id": ctx.run_id})
        return {"paged": True}

    def _send(self, ctx: StepContext, body: str, tag: str) -> dict:
        if self._texting(ctx.payload) == "stop":  # the caller's own STOP is honored even before the consent record catches up
            return {"sent": False, "reason": "opted_out"}
        result = self._sender.send(_digits(ctx.payload.get("phone")), body, f"{ctx.idem_key}:{tag}")
        if result.get("sent"):
            self._first_response(ctx)
        return {"sent": bool(result.get("sent")), "reason": result.get("reason", "")}

    def _first_response(self, ctx: StepContext) -> None:
        got = ctx.payload.get("received_at")
        seconds = (self.p["clock"].now() - datetime.fromisoformat(str(got).replace("Z", "+00:00"))).total_seconds() if got else 0
        self.p["events"].emit("first_response", {"seconds": seconds, "run_id": ctx.run_id})

    def _emergency_text(self, ctx: StepContext) -> dict:
        return self._send(ctx, templates.EMERGENCY, "emergency")

    def _close_spam(self, ctx: StepContext) -> dict:
        self.p["leads"].close(self._lead(ctx)["lead_id"], "spam")
        return {"closed": "spam", "restorable": True}

    def _close_other(self, ctx: StepContext) -> dict:
        why = "abusive" if "abusive" in (ctx.outputs or {}).get("triage", {}).get("flags", []) else "wrong_number"
        self.p["leads"].close(self._lead(ctx)["lead_id"], why)
        return {"closed": why, "restorable": True}

    def _block_apply(self, ctx: StepContext) -> dict:
        self.p["leads"].block(self._lead(ctx)["phone"])
        return {"blocked": True}

    def _decline_text(self, ctx: StepContext) -> dict:
        partners = ctx.payload.get("partners") or []
        body = templates.fill(templates.DECLINE_REFERRAL, partners=", ".join(partners)) if partners else templates.DECLINE
        return self._send(ctx, body, "decline")

    def _link_job(self, ctx: StepContext) -> dict:
        job = (ctx.outputs or {}).get("triage", {}).get("job_id", "")
        self.p["leads"].flag(self._lead(ctx)["lead_id"], f"linked_job:{job}" if job else "warranty_review")
        return {"job_id": job}

    def _office_flag(self, ctx: StepContext) -> dict:
        self.p["leads"].flag(self._lead(ctx)["lead_id"], "unpaid_balance")
        return {"flagged": "unpaid_balance"}

    def _authorization_flag(self, ctx: StepContext) -> dict:
        self.p["leads"].flag(self._lead(ctx)["lead_id"], "authorization_needed")
        return {"flagged": "authorization_needed"}

    def _text_back(self, ctx: StepContext) -> dict:
        pay, clock = ctx.payload, self.p["clock"]
        if pay.get("channel") != "call" or pay.get("call_status") not in ("missed", "voicemail"):
            return {"sent": False, "reason": "not_a_missed_call"}
        now = clock.now()
        if (now - datetime.fromisoformat(str(pay.get("received_at")).replace("Z", "+00:00"))) > timedelta(seconds=60):
            return {"sent": False, "reason": "too_late"}
        if clock.quiet(now):
            return {"sent": False, "reason": "quiet_hours"}
        template = templates.TEXT_BACK if clock.is_open(now) else templates.AFTER_HOURS
        return self._send(ctx, templates.fill(template, pay.get("name", "")), "text_back")

    def _send_draft(self, ctx: StepContext) -> dict:
        return self._send(ctx, str(ctx.payload.get("draft_message") or ""), "draft")

    def _finish(self, ctx: StepContext) -> dict:
        triage = (ctx.outputs or {}).get("triage", {})
        self.p["events"].emit("lead_response_finished", {"run_id": ctx.run_id, "path": triage.get("path", "merged"), "priority": triage.get("priority", "")})
        return {"path": triage.get("path", "merged")}
