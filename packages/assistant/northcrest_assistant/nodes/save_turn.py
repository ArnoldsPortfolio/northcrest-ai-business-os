"""Persist the owner line and the assistant reply. Audio is never stored."""

import json
from decimal import Decimal

from northcrest_governance.service import GovernanceService
from northcrest_governance.wrapping import as_data
from northcrest_observability import redact_prompt

from northcrest_assistant.mock_replies import MockReplyWriter
from northcrest_assistant.ports import ThreadStorePort
from northcrest_assistant.schemas import NewMessage


class SaveTurn:
    def __init__(self, threads: ThreadStorePort, governance: GovernanceService | None = None) -> None:
        self._threads = threads
        self._governance = governance
        self._writer = MockReplyWriter()

    def run(self, state: dict) -> dict:
        reply = state.get("reply_text") or self._writer.write(state.get("user_text") or "", state.get("fleet") or {})
        if self._governance is not None:
            reply = self._governance.screen_output(reply)
        cost = self._cost(state)
        self._threads.append_message(self._owner(state))
        for item in state.get("tool_results") or []:
            self._threads.append_message(self._tool(state, item))
        saved = self._threads.append_message(self._assistant(state, reply, cost))
        self._threads.set_title_if_blank(state["thread_id"], (state.get("user_text") or "")[:80])
        return {"reply_text": reply, "saved_reply": saved, "cost_amount": cost}

    def _owner(self, state: dict) -> NewMessage:
        return NewMessage(
            thread_id=state["thread_id"],
            role="owner",
            modality=state.get("modality") or "text",
            body=state.get("user_text") or "",
        )

    def _assistant(self, state: dict, reply: str, cost: Decimal) -> NewMessage:
        return NewMessage(
            thread_id=state["thread_id"],
            role="assistant",
            modality="text",
            body=reply,
            model=state.get("model") or "mock",
            input_tokens=int(state.get("input_tokens") or 0),
            output_tokens=int(state.get("output_tokens") or 0),
            cost_amount=cost,
        )

    def _tool(self, state: dict, item: dict) -> NewMessage:
        body = redact_prompt(as_data("tool", json.dumps(item.get("result"), default=str)))
        return NewMessage(
            thread_id=state["thread_id"],
            role="tool",
            modality="text",
            body=body,
            tool_name=str(item.get("name") or ""),
        )

    def _cost(self, state: dict) -> Decimal:
        if self._governance is None:
            return Decimal("0")
        amount = self._governance.price_tokens(int(state.get("input_tokens") or 0), int(state.get("output_tokens") or 0))
        self._governance.record_cost("personal_assistant", str(state.get("governance_run_id") or ""), amount)
        return amount
