"""Run one owner-confirmed action and give back a receipt. Confirming twice runs it once."""

import logging
from datetime import datetime, timezone

from northcrest_core.pilot import PilotCapExceeded

from northcrest_assistant import desk_intake
from northcrest_assistant.actions import clean, details, meeting_end, payload_hash, summary
from northcrest_assistant.approval_policy import can_approve
from northcrest_assistant.errors import AssistantForbidden, AssistantNotFound, AssistantRejected
from northcrest_assistant.permissions import CARD_POLICIES

logger = logging.getLogger("northcrest.assistant")
NO_EMAIL = "Email isn't set up on this server. Nothing was sent."
_HREF = {"create_meeting": "/dispatch"}


def present_action(row: dict) -> dict:
    """The public shape of an action: what it will do, then what happened."""
    kind = str(row["kind"])
    result = row.get("result") or {}
    return {
        "id": str(row["id"]),
        "kind": kind,
        "summary": str(row["summary"]),
        "details": details(kind, row.get("args") or {}),
        "status": str(row["status"]),
        "note": str(result.get("note") or ""),
        "href": _HREF.get(kind, "") if row["status"] == "done" else "",
    }


class ActionService:
    def __init__(self, store, outbound, mailer=None, log=None, desk=None) -> None:
        self._desk = desk
        self._log = log
        self._store = store
        self._outbound = outbound
        self._mailer = mailer

    def present(self, row: dict) -> dict:
        return present_action(row)

    def confirm(self, role: str, user_id: str, action_id: str, edits: dict | None = None) -> dict:
        """Approve, optionally with the owner's edits. Approval holds only for the exact text that was shown, and only until it expires."""
        row = self._claim(role, action_id)
        if row["status"] != "proposed":
            return self.present(row)
        stop = self._unfit(row)
        if stop:
            return stop
        if edits:
            row = self._edited(row, edits)
        try:
            # A savepoint: if the write or the send fails, nothing it logged along the way is kept.
            with self._store.attempt():
                note = self._run(row, user_id)
            status = "done"
        except AssistantRejected as exc:
            note, status = str(exc), "failed"
        except PilotCapExceeded:
            raise
        except Exception:
            logger.exception("assistant action failed kind=%s", row["kind"])
            note, status = "That did not go through. Nothing was changed.", "failed"
        self._record(row, user_id, {"done": "completed"}.get(status, "failed"), note)
        return self.present(self._store.finish(action_id, status, {"note": note}))

    def _unfit(self, row: dict) -> dict | None:
        if row.get("expires_at") and datetime.fromisoformat(str(row["expires_at"])) <= datetime.now(timezone.utc):
            self._record(row, "", "expired", "This waited too long. Ask again.")
            return self.present(self._store.finish(str(row["id"]), "expired", {"note": "This waited too long. Ask again."}))
        if row.get("payload_hash") and row["payload_hash"] != payload_hash(str(row["kind"]), row["args"]):
            note = "This changed after it was proposed. Nothing was done. Ask again."
            self._record(row, "", "failed", note)
            return self.present(self._store.finish(str(row["id"]), "failed", {"note": note}))
        return None

    def _edited(self, row: dict, edits: dict) -> dict:
        kind = str(row["kind"])
        merged = {**row["args"], **{key: value for key, value in edits.items() if key in row["args"]}}
        cleaned = clean(kind, merged, datetime.now(timezone.utc))
        if cleaned is None:
            raise AssistantRejected("Those changes do not look right.")
        return self._store.revise(str(row["id"]), cleaned, summary(kind, cleaned))

    def defer(self, role: str, action_id: str, hours: int = 24) -> dict:
        """Set it aside. It leaves the pending list and comes back later, still bound to the same text."""
        row = self._claim(role, action_id)
        if row["status"] != "proposed":
            return self.present(row)
        return self.present(self._store.defer(action_id, min(max(hours, 1), 168)))

    def cancel(self, role: str, action_id: str) -> dict:
        row = self._claim(role, action_id)
        if row["status"] != "proposed":
            return self.present(row)
        self._record(row, "", "canceled", "Cancelled. Nothing was changed.")
        return self.present(self._store.finish(action_id, "cancelled", {"note": "Cancelled. Nothing was changed."}))

    def _record(self, row: dict, user_id: str, state: str, note: str) -> None:
        """The ledger line for a card the owner answered. A ledger fault never undoes the owner's answer."""
        if self._log is None:
            return
        policy = CARD_POLICIES.get(str(row["kind"]))
        try:
            self._log.record(
                {
                    "tool": str(row["kind"]),
                    "level": policy.level if policy else 3,
                    "approval": "card",
                    "summary": str(row["summary"]),
                    "args": row.get("args") or {},
                    "state": state,
                    "error": note if state == "failed" else "",
                    "result": {"note": note},
                    "thread_id": row.get("thread_id"),
                    "agent_key": "personal_assistant",
                    "actor": user_id,
                }
            )
        except Exception:
            logger.exception("action log write failed kind=%s", row["kind"])

    def _claim(self, role: str, action_id: str) -> dict:
        row = self._store.lock(action_id)
        if row is None:
            raise AssistantNotFound()
        if not can_approve(role, str(row["kind"])):
            raise AssistantForbidden("Your role cannot answer this one. Ask someone who can.")
        return row

    def _run(self, row: dict, user_id: str) -> str:
        kind, args = str(row["kind"]), row["args"]
        if kind == "add_contact":
            self._store.add_contact(args)
            return "Contact saved."
        if kind == "create_meeting":
            self._store.add_meeting({**args, "ends_at": meeting_end(args)}, user_id)
            return "Added to the calendar."
        if kind == "create_task":
            self._store.add_task({"title": args["title"], "due_at": datetime.fromisoformat(args["due_at"]) if args["due_at"] else None}, user_id)
            return "Task created."
        if kind == "create_quote":
            return self._quote(args)
        return self._email(args, user_id)

    def _quote(self, args: dict) -> str:
        fields, reason = desk_intake.clean_quote(args)
        if reason or self._desk is None:
            raise AssistantRejected(reason or "Quotes cannot be saved from here right now.")
        self._desk.create_quote(fields)
        return "Draft quote saved. It was not sent to the customer."

    def _email(self, args: dict, user_id: str) -> str:
        if self._mailer is None:
            raise AssistantRejected(NO_EMAIL)
        own = self._store.owner_email(user_id)
        to = args["to"] or own
        if not to:
            raise AssistantRejected("There is no address to send this to.")
        # Mail to the owner's own address needs no customer consent. Anyone else goes through the consent check.
        if to.lower() != own.lower():
            outcome = self._outbound.confirm("owner", "email", to, args["body"], True)
            if not outcome.get("sent"):
                raise AssistantRejected(str(outcome.get("reason") or "Nothing was sent."))
        else:
            self._outbound.log_own(args["body"])
        self._mailer.send(to, args["subject"], args["body"])
        return f"Email sent to {to}."


__all__ = ["ActionService", "NO_EMAIL", "summary"]
