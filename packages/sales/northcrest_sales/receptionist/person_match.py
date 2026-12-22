"""In-memory person-needed matching. Example vectors are precomputed per company."""

from __future__ import annotations

import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Protocol

from northcrest_sales.receptionist.person_embed import (
    NON_TRANSFER_EXAMPLES,
    TRANSFER_EXAMPLES,
    EmbeddingGuess,
    SentenceBank,
)

DEFAULT_EMBED_TIMEOUT_S = 0.4
_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="person-embed")


class PersonEmbedder(Protocol):
    """Embedding provider used by the receptionist matcher."""

    def embed(self, text: str) -> list[float]:
        """Return one vector for one sentence.

        Args:
            text: One caller or example sentence. Not a chunked document.

        Returns:
            The embedding vector.
        """
        ...


@dataclass(frozen=True)
class PersonExamples:
    """Per-company example sentences. Each sentence is one embedding."""

    transfer: dict[str, tuple[str, ...]]
    ordinary: tuple[str, ...]


@dataclass(frozen=True)
class MatchResult:
    """One embedding match, or a safe miss."""

    needs_person: bool
    reason: str
    score: float
    message: str
    late: bool = False
    failed: bool = False
    timed_out: bool = False
    elapsed_s: float = 0.0
    strong: bool = False
    margin: float = 0.0


DEFAULT_PERSON_EXAMPLES = PersonExamples(TRANSFER_EXAMPLES, NON_TRANSFER_EXAMPLES)


class TenantSentenceBank:
    """Example vectors for one company. Another tenant cannot read this bank."""

    def __init__(self, tenant_id: str, embedder: PersonEmbedder, examples: PersonExamples | None = None) -> None:
        """Precompute example vectors for one tenant.

        Args:
            tenant_id: The verified company id.
            embedder: The embedding provider.
            examples: Company examples, or the shared defaults.
        """
        if not str(tenant_id or "").strip():
            raise ValueError("tenant_id must come from the verified call")
        self.tenant_id = tenant_id
        chosen = examples or DEFAULT_PERSON_EXAMPLES
        self._bank = SentenceBank(embedder, chosen.transfer, chosen.ordinary)
        self._examples = chosen

    def guess(
        self,
        tenant_id: str,
        sentence: str,
        threshold: float,
        margin: float = 0.0,
        strong_margin: float = 0.05,
    ) -> EmbeddingGuess:
        """Compare one caller sentence with this company's examples.

        Args:
            tenant_id: Must match the bank tenant.
            sentence: The caller sentence.
            threshold: Development-set threshold.
            margin: How far a transfer score must beat the closest ordinary example.
            strong_margin: Margin that counts as a strong match.

        Returns:
            The similarity guess.

        Raises:
            ValueError: If the tenant id does not match this bank.
        """
        if tenant_id != self.tenant_id:
            raise ValueError("example bank tenant mismatch")
        return self._bank.guess(sentence, threshold, margin, strong_margin)


class PersonMatcher:
    """Runs one caller embedding with a strict time limit."""

    def __init__(
        self,
        bank: TenantSentenceBank,
        threshold: float,
        timeout_s: float = DEFAULT_EMBED_TIMEOUT_S,
        margin: float = 0.0,
        strong_margin: float = 0.05,
    ) -> None:
        """Store the company bank and limits.

        Args:
            bank: Precomputed vectors for this company.
            threshold: Threshold chosen on the development set.
            timeout_s: Strict wait limit in seconds.
            margin: How far a transfer score must beat the closest ordinary example.
            strong_margin: Margin that counts as a strong match.
        """
        self._bank = bank
        self._threshold = threshold
        self._timeout_s = timeout_s
        self._margin = margin
        self._strong_margin = strong_margin

    def start(self, tenant_id: str, sentence: str) -> Future:
        """Start the caller embedding without waiting.

        Args:
            tenant_id: The verified company id.
            sentence: The caller sentence.

        Returns:
            A future for the match.
        """
        future = _POOL.submit(self._bank.guess, tenant_id, sentence, self._threshold, self._margin, self._strong_margin)
        future.add_done_callback(_record_finish)
        return future

    def finish(self, future: Future, *, started: float) -> MatchResult:
        """Collect the match if the match itself finished within its time limit.

        Args:
            future: The running match.
            started: Match start time.

        Returns:
            The match, or a timeout or error result that must not change the turn alone.
            A match that finished within the limit is used even when Luna took longer.
        """
        if not future.done():
            remaining = self._timeout_s - (time.perf_counter() - started)
            if remaining <= 0:
                return _timeout_result(time.perf_counter() - started)
            try:
                future.result(timeout=remaining)
            except TimeoutError:
                return _timeout_result(time.perf_counter() - started)
            except Exception:
                return MatchResult(False, "none", 0.0, "The embedding match failed and was ignored.", False, True)
        elapsed = _elapsed(future, started)
        if elapsed > self._timeout_s:
            return _timeout_result(elapsed)
        try:
            guess = future.result(timeout=0)
        except Exception:
            return MatchResult(
                False,
                "none",
                0.0,
                "The embedding match failed and was ignored.",
                False,
                True,
                False,
                elapsed,
            )
        return MatchResult(
            guess.needs_person,
            guess.reason,
            guess.score,
            guess.message,
            False,
            False,
            False,
            elapsed,
            guess.strong,
            guess.margin,
        )


def _record_finish(future: Future) -> None:
    """Store the match completion time on the future.

    Args:
        future: The finished match.

    Returns:
        None.
    """
    future.finished_at = time.perf_counter()  # type: ignore[attr-defined]


def _elapsed(future: Future, started: float) -> float:
    """Return how long the match itself took.

    Args:
        future: The finished match.
        started: Match start time.

    Returns:
        Seconds from start to the recorded completion, or to now if none was stored.
    """
    finished_at = getattr(future, "finished_at", None)
    if finished_at is None:
        return time.perf_counter() - started
    return float(finished_at) - started


def _timeout_result(elapsed: float) -> MatchResult:
    """Build the ignored result for a match that passed its time limit.

    Args:
        elapsed: Seconds the match ran.

    Returns:
        A timed-out match result.
    """
    return MatchResult(
        False,
        "none",
        0.0,
        "The embedding match passed its time limit and was ignored.",
        True,
        True,
        True,
        elapsed,
    )
