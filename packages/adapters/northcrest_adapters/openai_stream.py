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
