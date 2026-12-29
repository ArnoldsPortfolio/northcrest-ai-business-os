"""Streams one chat completion. The key stays on this object and is never logged."""

import logging
from collections.abc import Callable, Iterator
from uuid import uuid4

logger = logging.getLogger("northcrest.assistant")


class OpenAITokenStream:
    """The same OpenAI account as the assistant model adapter. Tests must not call stream."""

    def __init__(self, api_key: str, model: str) -> None:
        self._api_key = api_key
        self._model = model
        self._usage: Callable[[str, str | None, str, str, int, int], None] | None = None
        self._turn = ""
        self.kind = "reply"  # the next-step suggestions set this to "followups" while they run
        self._thread: str | None = None

    def attach_usage(self, record: Callable[[str, str | None, str, str, int, int], None]) -> None:
        """Where token counts go: turn id, thread id, kind, model, prompt tokens, completion tokens."""
        self._usage = record

    def begin_turn(self, thread_id: str | None) -> None:
        """Every model call until the next begin_turn belongs to one chat turn."""
        self._turn = str(uuid4())
        self._thread = thread_id

    def _count(self, kind: str, usage) -> None:
        """A missing or failing counter never touches the reply."""
        if self._usage is None or usage is None:
            return
        try:
            self._usage(self._turn or str(uuid4()), self._thread, kind, self._model, int(usage.prompt_tokens or 0), int(usage.completion_tokens or 0))
        except Exception:
            logger.exception("model usage was not recorded")

    def stream(self, messages: list[dict[str, str]]) -> Iterator[str]:
        from openai import OpenAI

        response = OpenAI(api_key=self._api_key).chat.completions.create(
            model=self._model,
            messages=api_messages(messages),  # type: ignore[arg-type]
            stream=True,
            stream_options={"include_usage": True},
        )
        for chunk in response:
            self._count(self.kind, getattr(chunk, "usage", None))
            choices = getattr(chunk, "choices", None) or []
            if not choices:
                continue
            delta = getattr(choices[0].delta, "content", None) or ""
            if delta:
                yield str(delta)

    def stream_with_tools(self, messages: list[dict], tools: list[dict]) -> Iterator[tuple[str, object]]:
        """Text as it comes. Tool calls arrive in pieces, so they are gathered and given once at the end."""
        from openai import OpenAI

        extra = {"tools": tools, "parallel_tool_calls": True} if tools else {}
        response = OpenAI(api_key=self._api_key).chat.completions.create(
            model=self._model,
            messages=api_messages(messages),  # type: ignore[arg-type]
            stream=True,
            stream_options={"include_usage": True},
            **extra,  # type: ignore[arg-type]
        )
        pending: dict[int, dict] = {}
        for chunk in response:
            self._count("reply", getattr(chunk, "usage", None))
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


def api_messages(messages: list[dict]) -> list[dict]:
    """Files travel on a message as `files_text` and `images`. The model call turns them into content parts."""
    out: list[dict] = []
    for item in messages:
        extra_text = item.get("files_text")
        images = item.get("images")
        if not extra_text and not images:
            out.append(item)
            continue
        text = str(item.get("content") or "")
        if extra_text:
            text = f"{text}\n\n{extra_text}".strip()
        parts: list[dict] = [{"type": "text", "text": text}]
        parts.extend({"type": "image_url", "image_url": {"url": url}} for url in images or [])
        out.append({key: value for key, value in item.items() if key not in ("files_text", "images", "content")} | {"content": parts})
    return out


def _gather(pending: dict[int, dict], piece) -> None:
    slot = pending.setdefault(int(piece.index), {"id": "", "name": "", "arguments": ""})
    if getattr(piece, "id", None):
        slot["id"] = piece.id
    function = getattr(piece, "function", None)
    if function is not None:
        slot["name"] += getattr(function, "name", None) or ""
        slot["arguments"] += getattr(function, "arguments", None) or ""
