"""Benchmark-only sentence embeddings for person-needed comparison.

This module is not imported by the conversation turn, the session, or the verifier.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from northcrest_harness.embedding import EmbeddingPort

TRANSFER_EXAMPLES: dict[str, tuple[str, ...]] = {
    "price_quote": (
        "Please tell me what a new condenser would cost.",
        "I need a price for replacing the whole system.",
    ),
    "complaint": (
        "I am unhappy with how the last visit was handled.",
        "The technician left the job unfinished and was rude.",
    ),
    "billing": (
        "There is a charge on my account that I do not recognize.",
        "The bill is higher than the amount I agreed to.",
    ),
    "refund": (
        "I want the payment returned for work that was not done.",
        "Please give back the money I paid for that visit.",
    ),
    "warranty": (
        "The replacement part failed while it should still be covered.",
        "Your guarantee should pay for this broken motor.",
    ),
    "job_status": (
        "Has a technician been sent to the house yet?",
        "I am waiting to hear when the crew will get here.",
    ),
    "diagnosis": (
        "Why does the heater shut itself off after a few minutes?",
        "What is causing the burning smell from the furnace?",
    ),
    "person": (
        "I need to speak with a supervisor about this call.",
        "Please put someone from the office on the line.",
    ),
}

NON_TRANSFER_EXAMPLES: tuple[str, ...] = (
    "Please book a visit for tomorrow morning.",
    "What time do you open today?",
    "Do you serve this ZIP code?",
    "The kitchen sink is leaking and I need a plumber.",
    "I do not want a refund. I just want the appointment.",
    "How much is the visit fee?",
)


@dataclass(frozen=True)
class EmbeddingGuess:
    """One similarity guess. Used only by the benchmark."""

    needs_person: bool
    reason: str
    score: float
    message: str


class SentenceBank:
    """In-memory example sentences and their vectors."""

    def __init__(
        self,
        embedder: EmbeddingPort,
        transfer: dict[str, tuple[str, ...]] | None = None,
        ordinary: tuple[str, ...] | None = None,
    ) -> None:
        """Embed the example sentences once and keep them in memory.

        Args:
            embedder: The embedding port.
            transfer: Transfer example sentences by reason. Defaults to the shared examples.
            ordinary: Non-transfer example sentences. Defaults to the shared examples.
        """
        chosen_transfer = transfer or TRANSFER_EXAMPLES
        chosen_ordinary = ordinary or NON_TRANSFER_EXAMPLES
        self._transfer = {reason: tuple(embedder.embed(sentence) for sentence in sentences) for reason, sentences in chosen_transfer.items()}
        self._ordinary = tuple(embedder.embed(sentence) for sentence in chosen_ordinary)
        self._embedder = embedder

    def guess(self, sentence: str, threshold: float) -> EmbeddingGuess:
        """Compare one caller sentence with the example bank.

        Args:
            sentence: The caller sentence.
            threshold: The minimum transfer similarity chosen on the development set.

        Returns:
            A guess. A near miss stays ordinary when it is closer to a non-transfer example.
        """
        vector = self._embedder.embed(sentence)
        reason, transfer_score = _best_transfer(vector, self._transfer)
        ordinary_score = max((_cosine(vector, example) for example in self._ordinary), default=0.0)
        if transfer_score >= threshold and transfer_score > ordinary_score:
            return EmbeddingGuess(True, reason, transfer_score, "The sentence is closer to a transfer example.")
        return EmbeddingGuess(False, "none", transfer_score, "The sentence is closer to a non-transfer example.")


def choose_threshold(bank: SentenceBank, development: tuple) -> float:
    """Choose a similarity threshold on the development set only.

    Args:
        bank: The in-memory example bank.
        development: Development sentences. Held-out sentences must not be passed here.

    Returns:
        The threshold with the best development accuracy. Ties keep the higher threshold.
    """
    best_threshold = 0.80
    best_hits = -1
    for step in range(50, 96):
        threshold = step / 100
        hits = 0
        for row in development:
            guess = bank.guess(row.text, threshold)
            if guess.needs_person is row.needs_person:
                hits += 1
        if hits >= best_hits:
            best_hits = hits
            best_threshold = threshold
    return best_threshold


def _best_transfer(vector: list[float], bank: dict[str, tuple[list[float], ...]]) -> tuple[str, float]:
    """Return the closest transfer reason and its score.

    Args:
        vector: The caller sentence vector.
        bank: Transfer example vectors by reason.

    Returns:
        The best reason and cosine score.
    """
    best_reason = "person"
    best_score = -1.0
    for reason, examples in bank.items():
        score = max((_cosine(vector, example) for example in examples), default=-1.0)
        if score > best_score:
            best_reason = reason
            best_score = score
    return best_reason, best_score


def _cosine(left: list[float], right: list[float]) -> float:
    """Return cosine similarity, or 0 when either vector is empty.

    Args:
        left: First vector.
        right: Second vector.

    Returns:
        Cosine similarity in a safe numeric range.
    """
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return dot / (left_norm * right_norm)
