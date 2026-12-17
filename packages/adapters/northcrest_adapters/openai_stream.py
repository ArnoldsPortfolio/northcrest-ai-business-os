"""Streams one chat completion. The key stays on this object and is never logged."""

from collections.abc import Iterator


class OpenAITokenStream:
    """The same OpenAI account as the assistant model adapter. Tests must not call stream."""

    def __init__(self, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model

    def stream(self, messages: list[dict[str, str]]) -> Iterator[str]:
        from openai import OpenAI

        response = OpenAI(api_key=self._api_key).chat.completions.create(
            model=self._model,
            messages=messages,  # type: ignore[arg-type]
            stream=True,
        )
        for chunk in response:
            choices = getattr(chunk, "choices", None) or []
            if not choices:
                continue
            delta = getattr(choices[0].delta, "content", None) or ""
            if delta:
                yield str(delta)

    def stream_with_tools(self, messages: list[dict], tools: list[dict]) -> Iterator[tuple[str, object]]:
        """Text as it comes. Tool calls arrive in pieces, so they are gathered and given once at the end."""
        from openai import OpenAI

        extra = {"tools": tools} if tools else {}
        response = OpenAI(api_key=self._api_key).chat.completions.create(
            model=self._model,
            messages=messages,  # type: ignore[arg-type]
            stream=True,
            **extra,  # type: ignore[arg-type]
        )
        pending: dict[int, dict] = {}
        for chunk in response:
            choices = getattr(chunk, "choices", None) or []
            if not choices:
                continue
            delta = choices[0].delta
            text = getattr(delta, "content", None) or ""
            if text:
                yield ("text", str(text))
            for piece in getattr(delta, "tool_calls", None) or []:
                _gather(pending, piece)
        if pending:
            yield ("calls", [pending[index] for index in sorted(pending)])


def _gather(pending: dict[int, dict], piece) -> None:
    slot = pending.setdefault(int(piece.index), {"id": "", "name": "", "arguments": ""})
    if getattr(piece, "id", None):
        slot["id"] = piece.id
    function = getattr(piece, "function", None)
    if function is not None:
        slot["name"] += getattr(function, "name", None) or ""
        slot["arguments"] += getattr(function, "arguments", None) or ""
