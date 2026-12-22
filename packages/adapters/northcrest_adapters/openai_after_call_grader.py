"""OpenAI adapter for after-call receptionist grading. The key is never logged."""

from __future__ import annotations

from typing import Protocol

from northcrest_sales.receptionist.after_call.errors import (
    GraderInvalidJsonError,
    GraderMissingApiKeyError,
    GraderRateLimitError,
    GraderTimeoutError,
)
from northcrest_sales.receptionist.after_call.model_json import parse_grader_model_json
from northcrest_sales.receptionist.after_call.types import GraderModelRequest, GraderModelResponse
from northcrest_sales.receptionist.models import ReceptionistModel, resolve_receptionist_model
from openai import OpenAI


class ChatCompletionsClient(Protocol):
    """The small client surface the grader adapter needs."""

    chat: object


class OpenAIAfterCallGrader:
    """One reused OpenAI client. After-call only, never on the live call path."""

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        client: ChatCompletionsClient | OpenAI | None = None,
        timeout: float = 20.0,
    ) -> None:
        """Create the adapter.

        Args:
            api_key: The OpenAI API key. Empty is rejected later, not logged.
            model: A receptionist catalog model name.
            client: Optional injected client for tests.
            timeout: Seconds to wait for one grading response.

        Raises:
            UnknownReceptionistModel: The model name is not in the catalog.
        """

        self._api_key = api_key
        self._spec: ReceptionistModel = resolve_receptionist_model(model)
        self._client = client
        self._timeout = timeout

    def __repr__(self) -> str:
        """Return a representation that never includes the key.

        Returns:
            A short adapter label.
        """

        return f"OpenAIAfterCallGrader(model={self._spec.name!r})"

    def grade_receptionist_turns(self, request: GraderModelRequest) -> GraderModelResponse:
        """Ask the model to grade one chunk of turns.

        Args:
            request: Instructions and redacted transcript data.

        Returns:
            Parsed per-turn grades.

        Raises:
            GraderMissingApiKeyError: No API key is set.
            GraderTimeoutError: The model did not answer in time.
            GraderRateLimitError: The model hit a rate limit.
            GraderInvalidJsonError: The model answer was not complete JSON.
        """

        if not str(self._api_key or "").strip() and self._client is None:
            raise GraderMissingApiKeyError("missing API key")
        try:
            raw = self._complete(request)
        except GraderMissingApiKeyError:
            raise
        except Exception as exc:
            raise _map_openai_error(exc) from exc
        return parse_grader_model_json(raw, request.turn_indexes)

    def _complete(self, request: GraderModelRequest) -> str:
        """Send one non-streaming Chat Completions request.

        Args:
            request: Instructions and transcript data.

        Returns:
            The model text.
        """

        payload: dict[str, object] = {
            "model": self._spec.name,
            "messages": [
                {"role": "system", "content": request.instructions},
                {"role": "user", "content": request.transcript_json},
            ],
            "response_format": {"type": "json_object"},
            "stream": False,
        }
        if self._spec.reasoning_effort is not None:
            payload["reasoning_effort"] = self._spec.reasoning_effort
        response = self._sdk().chat.completions.create(**payload)
        choices = getattr(response, "choices", None) or []
        if not choices:
            raise GraderInvalidJsonError("model returned no choices")
        message = getattr(choices[0], "message", None)
        return str(getattr(message, "content", None) or "")

    def _sdk(self) -> ChatCompletionsClient | OpenAI:
        """Return the injected client or build one.

        Returns:
            An OpenAI-compatible client.
        """

        if self._client is not None:
            return self._client
        self._client = OpenAI(api_key=self._api_key, timeout=self._timeout, max_retries=0)
        return self._client


def build_after_call_grader(
    api_key: str,
    model: str,
    *,
    client: ChatCompletionsClient | OpenAI | None = None,
    timeout: float = 20.0,
) -> OpenAIAfterCallGrader:
    """Build a live after-call grader after checking the model name.

    Args:
        api_key: The OpenAI API key.
        model: A receptionist catalog model name.
        client: Optional injected client for tests.
        timeout: Seconds to wait for one grading response.

    Returns:
        The OpenAI grading adapter.

    Raises:
        UnknownReceptionistModel: The model name is not in the catalog.
        GraderMissingApiKeyError: The key is empty and no client was injected.
    """

    if not str(api_key or "").strip() and client is None:
        raise GraderMissingApiKeyError("missing API key")
    resolve_receptionist_model(model)
    return OpenAIAfterCallGrader(api_key, model, client=client, timeout=timeout)


def _map_openai_error(exc: Exception) -> Exception:
    """Map vendor errors onto typed grader failures.

    Args:
        exc: The error raised by the client.

    Returns:
        A typed grader error, or the original error when it is already typed.
    """

    name = type(exc).__name__.lower()
    text = str(exc).lower()
    if "timeout" in name or "timeout" in text:
        return GraderTimeoutError("grading model timed out")
    if "ratelimit" in name or "rate limit" in text or "429" in text:
        return GraderRateLimitError("grading model hit a rate limit")
    if isinstance(exc, (GraderInvalidJsonError, GraderTimeoutError, GraderRateLimitError, GraderMissingApiKeyError)):
        return exc
    return GraderInvalidJsonError("grading model failed")
