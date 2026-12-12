"""Call the model once. A tripped loop guard ends the tool loop."""

from northcrest_core.loop_guard import GuardBudget, LoopGuard
from northcrest_observability import redact_prompt

from northcrest_assistant.mock_replies import MockReplyWriter
from northcrest_assistant.ports import ModelPort
from northcrest_assistant.schemas import ModelMessage, ModelRequest
from northcrest_assistant.tools import ToolRunner

_TOOL_CAP = 6


class CallModel:
    def __init__(self, model: ModelPort, tools: ToolRunner) -> None:
        self._model = model
        self._tools = tools
        self._guard = LoopGuard()
        self._writer = MockReplyWriter()

    def run(self, state: dict) -> dict:
        if self._tripped(state):
            return self._stop(state, "tool_budget")
        reply = self._model.respond(self._request(state))
        tokens = self._tokens(state, reply.input_tokens, reply.output_tokens)
        empty = not reply.text.strip() and not reply.tool_calls
        if reply.failed or empty:
            return {**tokens, "pending": [], "reply_text": self._fallback(state, reply.failed), "model": reply.model or "mock"}
        if reply.tool_calls:
            return {**tokens, "pending": [self._call(call) for call in reply.tool_calls], "model": reply.model, "reply_text": ""}
        return {**tokens, "pending": [], "reply_text": reply.text, "model": reply.model}

    def _tripped(self, state: dict) -> bool:
        decision = self._guard.evaluate(
            {"tool_call_count": int(state.get("tool_call_count") or 0)},
            GuardBudget(max_tool_calls=_TOOL_CAP),
        )
        return decision.tripped

    def _stop(self, state: dict, code: str) -> dict:
        text = state.get("reply_text") or self._fallback(state, unavailable=False)
        return {"pending": [], "stop_reason": code, "reply_text": text}

    def _request(self, state: dict) -> ModelRequest:
        messages = [ModelMessage(item["role"], redact_prompt(item["body"])) for item in state.get("history") or []]
        messages.append(ModelMessage("owner", state.get("user_text") or ""))
        return ModelRequest(
            instructions=state.get("instructions") or "",
            messages=tuple(messages),
            tools=self._tools.definitions(),
            fleet=state.get("fleet") or {},
            tool_results=tuple(state.get("tool_results") or []),
        )

    def _tokens(self, state: dict, added_in: int, added_out: int) -> dict:
        return {
            "input_tokens": int(state.get("input_tokens") or 0) + added_in,
            "output_tokens": int(state.get("output_tokens") or 0) + added_out,
        }

    def _fallback(self, state: dict, unavailable: bool) -> str:
        return self._writer.write(state.get("user_text") or "", state.get("fleet") or {}, unavailable=unavailable)

    def _call(self, call) -> dict:
        return {"name": call.name, "arguments": call.arguments, "call_id": call.call_id}
