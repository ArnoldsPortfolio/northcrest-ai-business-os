"""Persist the owner line and the assistant reply. Audio is never stored."""

import json

from northcrest_assistant.mock_replies import MockReplyWriter
from northcrest_assistant.ports import ThreadStorePort
from northcrest_assistant.schemas import NewMessage


class SaveTurn:
    def __init__(self, threads: ThreadStorePort) -> None:
        self._threads = threads
        self._writer = MockReplyWriter()

    def run(self, state: dict) -> dict:
        reply = state.get("reply_text") or self._writer.write(state.get("user_text") or "", state.get("fleet") or {})
        self._threads.append_message(self._owner(state))
        for item in state.get("tool_results") or []:
            self._threads.append_message(self._tool(state, item))
        saved = self._threads.append_message(self._assistant(state, reply))
        self._threads.set_title_if_blank(state["thread_id"], (state.get("user_text") or "")[:80])
        return {"reply_text": reply, "saved_reply": saved}

    def _owner(self, state: dict) -> NewMessage:
        return NewMessage(
            thread_id=state["thread_id"],
            role="owner",
            modality=state.get("modality") or "text",
            body=state.get("user_text") or "",
        )

    def _assistant(self, state: dict, reply: str) -> NewMessage:
        return NewMessage(
            thread_id=state["thread_id"],
            role="assistant",
            modality="text",
            body=reply,
            model=state.get("model") or "mock",
            input_tokens=int(state.get("input_tokens") or 0),
            output_tokens=int(state.get("output_tokens") or 0),
        )

    def _tool(self, state: dict, item: dict) -> NewMessage:
        return NewMessage(
            thread_id=state["thread_id"],
            role="tool",
            modality="text",
            body=json.dumps(item.get("result"), default=str),
            tool_name=str(item.get("name") or ""),
        )
