"""In-memory person-needed matching. Example vectors are precomputed per company.

MATCH_THRESHOLD, MATCH_MARGIN, and MATCH_STRONG_MARGIN were tested on
text-embedding-3-small. Retest if the model or the example phrases change.
"""

from __future__ import annotations

import logging
import os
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
# Tested on text-embedding-3-small. Retest if the model or the example phrases change.
MATCH_THRESHOLD = 0.50
MATCH_MARGIN = 0.04
MATCH_STRONG_MARGIN = 0.30
_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="person-embed")
_LOG = logging.getLogger(__name__)
_PROCESS_EMBEDDER: PersonEmbedder | None = None
_PROCESS_BANKS: dict[str, TenantSentenceBank] = {}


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
        margin: float = MATCH_MARGIN,
        strong_margin: float = MATCH_STRONG_MARGIN,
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
        threshold: float = MATCH_THRESHOLD,
        timeout_s: float = DEFAULT_EMBED_TIMEOUT_S,
        margin: float = MATCH_MARGIN,
        strong_margin: float = MATCH_STRONG_MARGIN,
    ) -> None:
        """Store the company bank and limits.

        The default limits were tested on text-embedding-3-small. Retest if the
        model or the example phrases change. The benchmark may pass other limits.

        Args:
            bank: Precomputed vectors for this company.
            threshold: Minimum transfer similarity. Defaults to the tested constant.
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


def build_live_person_matcher(tenant_id: str, embedder: PersonEmbedder | None = None) -> PersonMatcher | None:
    """Build the matcher a live call session would use.

    Example phrases are embedded once per process, not once per call. The
    stored limits were tested on text-embedding-3-small. Retest if the model
    or the example phrases change. This builder is not connected to live calls.

    Args:
        tenant_id: The verified company id.
        embedder: Optional embedder for tests. None uses text-embedding-3-small.

    Returns:
        A matcher that uses the stored limits, or None when there is no API key
        or the example embedding fails. The call then continues on the label
        and the code rules.
    """
    chosen = embedder if embedder is not None else _live_embedder()
    if chosen is None:
        return None
    try:
        bank = _process_bank(tenant_id, chosen)
    except Exception:
        _LOG.info("receptionist person match skipped: example embedding failed")
        return None
    return PersonMatcher(bank)


def reset_live_person_matcher_cache() -> None:
    """Drop the process example banks. Used by tests.

    Returns:
        None.
    """
    global _PROCESS_EMBEDDER
    _PROCESS_EMBEDDER = None
    _PROCESS_BANKS.clear()


def _live_embedder() -> PersonEmbedder | None:
    """Return the process embedder, or None when the API key is missing.

    Returns:
        The text-embedding-3-small embedder, or None.
    """
    global _PROCESS_EMBEDDER
    if _PROCESS_EMBEDDER is not None:
        return _PROCESS_EMBEDDER
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        _LOG.info("receptionist person match skipped: OPENAI_API_KEY is not set")
        return None
    from northcrest_harness.embedding import OpenAIEmbedder

    _PROCESS_EMBEDDER = OpenAIEmbedder(key)
    return _PROCESS_EMBEDDER


def _process_bank(tenant_id: str, embedder: PersonEmbedder) -> TenantSentenceBank:
    """Return this company's example bank, embedding the phrases once per process.

    Args:
        tenant_id: The verified company id.
        embedder: The embedding provider.

    Returns:
        The cached company bank.
    """
    cached = _PROCESS_BANKS.get(tenant_id)
    if cached is not None:
        return cached
    bank = TenantSentenceBank(tenant_id, embedder)
    _PROCESS_BANKS[tenant_id] = bank
    return bank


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
