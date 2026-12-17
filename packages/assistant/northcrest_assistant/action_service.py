"""Run one owner-confirmed action and give back a receipt. Confirming twice runs it once."""

import logging
from datetime import datetime

from northcrest_assistant.actions import details, meeting_end, summary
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
    def __init__(self, store, outbound, mailer=None, log=None) -> None:
        self._log = log
        self._store = store
        self._outbound = outbound
        self._mailer = mailer

    def present(self, row: dict) -> dict:
        return present_action(row)

    def confirm(self, role: str, user_id: str, action_id: str) -> dict:
        row = self._claim(role, action_id)
        if row["status"] != "proposed":
            return self.present(row)
        try:
            # A savepoint: if the write or the send fails, nothing it logged along the way is kept.
            with self._store.attempt():
                note = self._run(row, user_id)
            status = "done"
        except AssistantRejected as exc:
            note, status = str(exc), "failed"
        except Exception:
            logger.exception("assistant action failed kind=%s", row["kind"])
            note, status = "That did not go through. Nothing was changed.", "failed"
        self._record(row, user_id, {"done": "completed"}.get(status, "failed"), note)
        return self.present(self._store.finish(action_id, status, {"note": note}))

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
        if role != "owner":
            raise AssistantForbidden("Only the owner can confirm an action")
        row = self._store.lock(action_id)
        if row is None:
            raise AssistantNotFound()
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
        return self._email(args, user_id)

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
