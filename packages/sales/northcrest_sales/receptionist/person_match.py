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

    def guess(self, tenant_id: str, sentence: str, threshold: float) -> EmbeddingGuess:
        """Compare one caller sentence with this company's examples.

        Args:
            tenant_id: Must match the bank tenant.
            sentence: The caller sentence.
            threshold: Development-set threshold.

        Returns:
            The similarity guess.

        Raises:
            ValueError: If the tenant id does not match this bank.
        """
        if tenant_id != self.tenant_id:
            raise ValueError("example bank tenant mismatch")
        return self._bank.guess(sentence, threshold)


class PersonMatcher:
    """Runs one caller embedding with a strict time limit."""

    def __init__(self, bank: TenantSentenceBank, threshold: float, timeout_s: float = DEFAULT_EMBED_TIMEOUT_S) -> None:
        """Store the company bank and limits.

        Args:
            bank: Precomputed vectors for this company.
            threshold: Threshold chosen on the development set.
            timeout_s: Strict wait limit in seconds.
        """
        self._bank = bank
        self._threshold = threshold
        self._timeout_s = timeout_s

    def start(self, tenant_id: str, sentence: str) -> Future:
        """Start the caller embedding without waiting.

        Args:
            tenant_id: The verified company id.
            sentence: The caller sentence.

        Returns:
            A future for the match.
        """
        return _POOL.submit(self._bank.guess, tenant_id, sentence, self._threshold)

    def finish(self, future: Future, *, speech_started: bool, started: float) -> MatchResult:
        """Collect the match if it arrived before the limit and before a late cutoff.

        Args:
            future: The running match.
            speech_started: True when Luna has already produced a spoken sentence.
            started: Match start time.

        Returns:
            The match, or a failed or late result that must not change the turn alone.
        """
        remaining = self._timeout_s - (time.perf_counter() - started)
        if remaining <= 0:
            return MatchResult(False, "none", 0.0, "The embedding match passed its time limit and was ignored.", True, True)
        try:
            guess = future.result(timeout=remaining)
        except Exception:
            return MatchResult(False, "none", 0.0, "The embedding match failed and was ignored.", False, True)
        if speech_started:
            return MatchResult(False, "none", 0.0, "The embedding match arrived after speech started and was ignored.", True, False)
        return MatchResult(guess.needs_person, guess.reason, guess.score, guess.message)
