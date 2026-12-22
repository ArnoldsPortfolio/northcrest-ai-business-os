"""In-memory sentence embeddings for the person-needed match.

Example vectors are precomputed once. A turn does not query the database.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from northcrest_harness.embedding import EmbeddingPort

TRANSFER_EXAMPLES: dict[str, tuple[str, ...]] = {
    "price_quote": (
        "Please tell me what a new condenser would cost.",
        "I need a price for replacing the whole system.",
        "What is the installed price of a new heat pump?",
        "How much is a tankless water heater installation?",
    ),
    "complaint": (
        "I am unhappy with how the last visit was handled.",
        "The technician left the job unfinished and was rude.",
        "The crew left a mess and nobody followed up.",
        "I want to report how poorly the last appointment went.",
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
        "Did the office already send someone to the property?",
        "Has the crew left the shop for my address?",
    ),
    "diagnosis": (
        "Why does the heater shut itself off after a few minutes?",
        "What is causing the burning smell from the furnace?",
        "Why is the bedroom vent blowing warm air?",
        "What is making the outdoor unit rattle?",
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
    "What do you charge for the service call itself?",
    "Can I pay the visit with a card?",
    "Does the company carry a license and insurance?",
    "Have someone call me later today.",
    "I would like to leave a note for the office.",
    "Let me know when the crew is nearby.",
    "Please send a technician later today.",
    "Can you get a plumber out to the house?",
    "I need to move next Thursday's visit.",
    "Please cancel the appointment on Friday.",
    "Do you do duct cleaning?",
)


@dataclass(frozen=True)
class EmbeddingGuess:
    """One similarity guess. Used only by the benchmark."""

    needs_person: bool
    reason: str
    score: float
    message: str
    ordinary_score: float = 0.0
    margin: float = 0.0
    strong: bool = False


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
        self.margin = 0.0
        self.strong_margin = 0.0

    def embed_sentence(self, sentence: str) -> list[float]:
        """Embed one sentence once so a later search can reuse the vector.

        Args:
            sentence: One development or caller sentence.

        Returns:
            The sentence vector.
        """
        return self._embedder.embed(sentence)

    def guess(self, sentence: str, threshold: float, margin: float | None = None, strong_margin: float | None = None) -> EmbeddingGuess:
        """Compare one caller sentence with the example bank.

        Args:
            sentence: The caller sentence.
            threshold: The minimum transfer similarity chosen on the development set.
            margin: How far the transfer score must beat the ordinary score.
            strong_margin: The margin that counts as a strong match.

        Returns:
            A guess. A transfer flag needs the transfer score to beat the closest
            ordinary example by the tested margin.
        """
        chosen_margin = self.margin if margin is None else margin
        chosen_strong = self.strong_margin if strong_margin is None else strong_margin
        return self.guess_vector(self._embedder.embed(sentence), threshold, chosen_margin, chosen_strong)

    def guess_vector(self, vector: list[float], threshold: float, margin: float, strong_margin: float) -> EmbeddingGuess:
        """Compare one precomputed sentence vector with the example bank.

        Args:
            vector: The caller sentence vector.
            threshold: The minimum transfer similarity chosen on the development set.
            margin: How far the transfer score must beat the ordinary score.
            strong_margin: The margin that counts as a strong match.

        Returns:
            A guess. A transfer flag needs the transfer score to beat the closest
            ordinary example by the tested margin.
        """
        reason, transfer_score = _best_transfer(vector, self._transfer)
        ordinary_score = max((_cosine(vector, example) for example in self._ordinary), default=0.0)
        gap = transfer_score - ordinary_score
        if transfer_score >= threshold and gap >= margin:
            strong = gap >= strong_margin
            message = "The sentence beat the closest ordinary example by the tested margin."
            return EmbeddingGuess(True, reason, transfer_score, message, ordinary_score, gap, strong)
        return EmbeddingGuess(False, "none", transfer_score, "The sentence is closer to a non-transfer example.", ordinary_score, gap, False)


def choose_threshold(bank: SentenceBank, development: tuple) -> float:
    """Choose a similarity threshold on the development set only.

    Args:
        bank: The in-memory example bank.
        development: Development sentences. Held-out sentences must not be passed here.

    Returns:
        The threshold with the best development accuracy. Ties keep the higher threshold.
    """
    threshold, margin, strong_margin = choose_match_limits(bank, development)
    bank.margin = margin
    bank.strong_margin = strong_margin
    return threshold


def choose_match_limits(bank: SentenceBank, development: tuple) -> tuple[float, float, float]:
    """Choose threshold, margin, and strong margin on the development set only.

    Args:
        bank: The in-memory example bank.
        development: Development sentences. Held-out sentences must not be passed here.

    Returns:
        Threshold, ordinary-beat margin, and strong-match margin.
        Ties keep fewer unneeded transfers, then the higher margin.
    """
    vectors = tuple(bank.embed_sentence(row.text) for row in development)
    best = (0.80, 0.0, 0.05)
    best_hits = -1
    best_false = 10**9
    for threshold_step in range(50, 96):
        threshold = threshold_step / 100
        for margin_step in range(0, 21):
            margin = margin_step / 100
            hits, false = _score_limits(bank, development, vectors, threshold, margin)
            if hits > best_hits or (hits == best_hits and (false < best_false or (false == best_false and margin >= best[1]))):
                best_hits = hits
                best_false = false
                best = (threshold, margin, max(margin + 0.05, margin))
    strong = _choose_strong_margin(bank, development, vectors, best[0], best[1])
    return best[0], best[1], strong


def _score_limits(
    bank: SentenceBank,
    development: tuple,
    vectors: tuple[list[float], ...],
    threshold: float,
    margin: float,
) -> tuple[int, int]:
    """Score one threshold and margin on development rows.

    Args:
        bank: The in-memory example bank.
        development: Development sentences.
        vectors: One precomputed vector for each development sentence.
        threshold: Candidate transfer threshold.
        margin: Candidate ordinary-beat margin.

    Returns:
        Correct rows and unneeded transfer flags.
    """
    hits = 0
    false = 0
    for row, vector in zip(development, vectors, strict=True):
        guess = bank.guess_vector(vector, threshold, margin, margin)
        if guess.needs_person is row.needs_person:
            hits += 1
        elif guess.needs_person and not row.needs_person:
            false += 1
    return hits, false


def _choose_strong_margin(
    bank: SentenceBank,
    development: tuple,
    vectors: tuple[list[float], ...],
    threshold: float,
    margin: float,
) -> float:
    """Choose the strong-match margin on development rows.

    Args:
        bank: The in-memory example bank.
        development: Development sentences.
        vectors: One precomputed vector for each development sentence.
        threshold: The chosen transfer threshold.
        margin: The chosen ordinary-beat margin.

    Returns:
        The lowest margin at or above the ordinary-beat margin whose strong
        matches are at least as accurate as the weak matches. Ties keep the
        higher margin.
    """
    best = margin + 0.05
    best_score = -1.0
    for step in range(int(margin * 100), 31):
        strong_margin = step / 100
        score = _strong_accuracy(bank, development, vectors, threshold, margin, strong_margin)
        if score >= best_score:
            best_score = score
            best = strong_margin
    return best


def _strong_accuracy(
    bank: SentenceBank,
    development: tuple,
    vectors: tuple[list[float], ...],
    threshold: float,
    margin: float,
    strong_margin: float,
) -> float:
    """Return how often a strong development match is a true person-needed row.

    Args:
        bank: The in-memory example bank.
        development: Development sentences.
        vectors: One precomputed vector for each development sentence.
        threshold: The chosen transfer threshold.
        margin: The chosen ordinary-beat margin.
        strong_margin: Candidate strong margin.

    Returns:
        Strong-match precision, or 0 when no strong match fires.
    """
    strong = 0
    correct = 0
    for row, vector in zip(development, vectors, strict=True):
        guess = bank.guess_vector(vector, threshold, margin, strong_margin)
        if guess.needs_person and guess.strong:
            strong += 1
            if row.needs_person:
                correct += 1
    if strong == 0:
        return 0.0
    return correct / strong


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
