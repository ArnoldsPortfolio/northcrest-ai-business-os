"""F23. Typed failures retry. The diagram is not executed."""

from collections.abc import Callable

from northcrest_harness.errors import Exhausted, Retryable

_RETRYABLE = frozenset({"timeout", "unavailable", "rate_limited"})


class FailureClass:
    """Maps a port error onto the F23 table."""

    def classify(self, exc: Exception) -> str:
        kind = getattr(exc, "kind", "")
        if kind in _RETRYABLE or kind == "unauthorized" or kind == "invalid":
            return str(kind)
        if isinstance(exc, Retryable):
            return "unavailable"
        return "other"

    def retries(self, kind: str) -> bool:
        return kind in _RETRYABLE


class RetryBudget:
    """Three tries, same work, then exhaustion. Sleep stays at zero in-process."""

    def __init__(self, limit: int = 3) -> None:
        self._limit = limit
        self._classes = FailureClass()

    def call(self, action: Callable[[int], dict]) -> tuple[dict, int]:
        attempt = 0
        last = "unavailable"
        while attempt < self._limit:
            attempt += 1
            try:
                return action(attempt), attempt
            except Exception as exc:
                last = self._classes.classify(exc)
                if not self._classes.retries(last):
                    raise
        raise Exhausted(last)
