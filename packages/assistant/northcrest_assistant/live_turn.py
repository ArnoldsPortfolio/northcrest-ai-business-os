"""One personal-assistant reply. The harness screens the text. The model streams the words."""

import logging
from collections.abc import Iterator
from typing import Protocol

from northcrest_harness.gates import InputGate

from northcrest_assistant.confirm import honest_pending
from northcrest_assistant.permissions import refusal_reply, refused_in
from northcrest_assistant.plain_text import STYLE_RULE, strip_dividers_stream
from northcrest_assistant.reply_polish import polish_reply
from northcrest_assistant.schemas import NewMessage
from northcrest_assistant.suggestions import followups

logger = logging.getLogger("northcrest.assistant")

MISSING_MODEL = "The assistant model isn't configured right now. You can type again after it is connected."
FAILED_MODEL = "The assistant couldn't finish that reply. You can type again."
VOICE_UNAVAILABLE = "Voice isn't available right now — you can type instead."
_SYSTEM = (
    "You are the Personal Assistant for this home-services company. "
    "Use only the conversation and the desk note. Do not invent customers or prices. "
    "Do not send messages, change prices, book work, or move money."
)


class TokenSource(Protocol):
    def stream(self, messages: list[dict[str, str]]) -> Iterator[str]: ...


class ScriptedTokens:
    """Test stand-in. It never calls a network."""

    def __init__(self, parts: tuple[str, ...]) -> None:
        self.parts = parts

    def stream(self, messages: list[dict[str, str]]) -> Iterator[str]:
        _ = messages
        yield from self.parts


class LiveTurn:
    """Saves the owner line, streams the reply, then saves that reply on the same thread."""

    def __init__(self, threads, tokens: TokenSource | None, suggestions_for, loop=None) -> None:
        self._threads = threads
        self._tokens = tokens
        self._loop = loop
        self.owner_saved: dict = {}
        self._suggestions_for = suggestions_for
        self._gate = InputGate()
        self.saved: dict = {}
        self.suggestions: list = []

    def play(
        self,
        thread_id: str,
        text: str,
        modality: str,
        history: list[dict[str, str]],
        note: str = "",
        system: str = "",
        offline: str = "",
    ) -> Iterator[str | dict]:
        cleaned = self._gate.admit(text)
        self.owner_saved = self._threads.append_message(NewMessage(thread_id, "owner", modality, cleaned))  # type: ignore[arg-type]
        blocked = refused_in(cleaned)
        if blocked:
            yield {"id": "guardrail", "tool": "guardrail", "label": "Checking what can be done", "state": "done"}
            body = refusal_reply(blocked)
            yield body
            self.saved = self._threads.append_message(NewMessage(thread_id, "assistant", modality, body, model="harness"))  # type: ignore[arg-type]
            self.suggestions = self._next_steps(thread_id, history, cleaned, body)
            return
        yield {"id": "reason", "tool": "reason", "label": "Working through the request", "state": "done"}
        parts: list[str] = []
        for delta in self._deltas(history, cleaned, note, system, offline):
            if isinstance(delta, str):
                parts.append(delta)
            yield delta
        body = polish_reply("".join(parts) or MISSING_MODEL)
        pending = getattr(self._loop, "pending_confirm", None) if self._loop is not None else None
        if pending:
            body = honest_pending(body, str(pending.get("customer") or ""), pending.get("total") or "")
        self.saved = self._threads.append_message(NewMessage(thread_id, "assistant", modality, body, model="harness"))  # type: ignore[arg-type]
        self.suggestions = self._next_steps(thread_id, history, cleaned, body)

    def _next_steps(self, thread_id: str, history: list[dict[str, str]], text: str, reply: str) -> list:
        """Steps written from the conversation. If the model gives none, the desk steps ranked by topic stand in."""
        desk = self._suggestions_for(thread_id)
        ran = list(getattr(self._loop, "ran", []) or [])
        if self._tokens is None or reply in (MISSING_MODEL, FAILED_MODEL):
            return followups.grounded(desk, reply, ran)
        previous = getattr(self._tokens, "kind", None)
        if previous is not None:
            self._tokens.kind = "followups"  # type: ignore[union-attr]
        try:
            ran = list(getattr(self._loop, "ran", []) or [])
            raw = "".join(self._tokens.stream(followups.build_messages(history, text, reply, ran)))
        except Exception:
            logger.exception("follow-up suggestions failed")
            return followups.grounded(desk, reply, ran)
        finally:
            if previous is not None:
                self._tokens.kind = previous  # type: ignore[union-attr]
        asked = [item["content"] for item in history if item.get("role") == "user"] + [text]
        ran = list(getattr(self._loop, "ran", []) or [])
        own = followups.grounded(followups.present(followups.parse(raw, asked), thread_id), reply, ran)
        if own:
            return own
        return followups.grounded(desk, reply, ran)

    def _deltas(self, history: list[dict[str, str]], text: str, note: str = "", system: str = "", offline: str = "") -> Iterator[str | dict]:
        if self._tokens is None:
            logger.warning("OPENAI_API_KEY is not set; the assistant reply is not a model answer")
            yield offline.strip() or MISSING_MODEL
            return
        prompt = system.strip() or _SYSTEM
        if note.strip() and note.strip() not in prompt:
            prompt = f"{prompt} {note.strip()}"
        if STYLE_RULE not in prompt:
            prompt = f"{prompt}\n\n{STYLE_RULE}"
        messages = [{"role": "system", "content": prompt}, *history, {"role": "user", "content": text}]
        try:
            source = self._loop.run(messages) if self._loop is not None else self._tokens.stream(messages)
            yield from strip_dividers_stream(source)
        except Exception:
            logger.exception("assistant model stream failed")
            yield FAILED_MODEL
