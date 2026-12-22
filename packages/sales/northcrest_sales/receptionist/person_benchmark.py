"""Compare person-needed arms. Live numbers need OPENAI_API_KEY."""

from __future__ import annotations

import argparse
import os
import sys
import time

from northcrest_harness.embedding import OpenAIEmbedder

from northcrest_sales.receptionist.person_embed import SentenceBank, choose_threshold
from northcrest_sales.receptionist.person_match import PersonMatcher, TenantSentenceBank
from northcrest_sales.receptionist.person_sets import DEVELOPMENT, HELD_OUT, LabelledSentence
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.transfer import TransferControl

TENANT = "tenant-desert-peak"


def main(argv: list[str] | None = None) -> int:
    """Run the person-needed comparison.

    Args:
        argv: Command line arguments. None reads sys.argv.

    Returns:
        0 when the benchmark finishes. 2 when the OpenAI key is missing for a live run.
    """
    parser = argparse.ArgumentParser(description="Compare rules, Luna labels, and benchmark-only embeddings.")
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument("--rules-only", action="store_true", help="Score the code rules with no model and no embeddings.")
    args = parser.parse_args(argv)
    if args.rules_only:
        _print_rules_only()
        return 0
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        print("OPENAI_API_KEY is not set. Live Luna and embedding numbers were not measured.")
        print("Run: OPENAI_API_KEY=... python3 -m northcrest_sales.receptionist.person_benchmark --repeat 2")
        return 2
    return _run_live(key, max(args.repeat, 1))


def _print_rules_only() -> None:
    """Print code-rule counts. These are not live-model results.

    Args:
        None.

    Returns:
        None.
    """
    print("rules_only development and held-out counts. Not a live-model result.")
    for name, rows in (("development", DEVELOPMENT), ("held_out", HELD_OUT)):
        caught, missed, false = _score_rules(rows)
        print(f"{name} rules caught={caught} missed={missed} false={false}")


def _score_rules(rows: tuple[LabelledSentence, ...]) -> tuple[int, int, int]:
    """Score the current code rules on labelled sentences.

    Args:
        rows: Labelled caller sentences.

    Returns:
        Caught transfers, missed transfers, and unneeded transfers.
    """
    caught = missed = false = 0
    control = TransferControl(_NullPort())
    for row in rows:
        wanted = bool(control.code_wants_transfer(row.text))
        if row.needs_person and wanted:
            caught += 1
        elif row.needs_person:
            missed += 1
        elif wanted:
            false += 1
    return caught, missed, false


def _run_live(api_key: str, repeat: int) -> int:
    """Run the four live arms on the held-out set.

    Args:
        api_key: OpenAI key from the environment.
        repeat: How many times to repeat each held-out sentence.

    Returns:
        0 after printing the comparison.
    """
    from northcrest_adapters.openai_voice_llm import build_receptionist_llm

    from northcrest_sales.receptionist.turn import ReceptionistTurn

    embedder = OpenAIEmbedder(api_key)
    bank = SentenceBank(embedder)
    threshold = choose_threshold(bank, DEVELOPMENT)
    print(f"threshold_from_development={threshold:.2f}")
    llm = build_receptionist_llm(api_key, "gpt-5.6-luna")
    for arm in ("A", "B", "C", "D"):
        _run_arm(arm, llm, embedder, bank, threshold, repeat, ReceptionistTurn)
    return 0


def _run_arm(arm: str, llm, embedder, bank: SentenceBank, threshold: float, repeat: int, turn_cls) -> None:
    """Run one comparison arm and print raw counts.

    Args:
        arm: A, B, C, or D.
        llm: The receptionist model.
        bank: Embedding bank for arms C and D.
        threshold: Development threshold.
        repeat: Repeat count.
        turn_cls: ReceptionistTurn class.

    Returns:
        None.
    """
    caught = missed = false = 0
    first_words: list[float] = []
    totals: list[float] = []
    input_tokens = 0
    output_tokens = 0
    use_label = arm in {"B", "D"}
    use_embed = arm in {"C", "D"}
    for _ in range(repeat):
        for row in HELD_OUT:
            started = time.perf_counter()
            matcher = PersonMatcher(TenantSentenceBank(TENANT, embedder), threshold) if use_embed else None
            session = CallSession(TENANT, published_fee="$89", person_matcher=matcher)
            session.hear("hello")
            spoken = turn_cls(llm, ask_label=use_label).run(session, row.text)
            totals.append((time.perf_counter() - started) * 1000)
            if spoken.timing.first_sentence_ms is not None:
                first_words.append(spoken.timing.first_sentence_ms)
            input_tokens += spoken.timing.input_tokens
            output_tokens += spoken.timing.output_tokens
            transferred = session.machine.state.value == "TRANSFER" or spoken.code_only == "transfer"
            if row.needs_person and transferred:
                caught += 1
            elif row.needs_person:
                missed += 1
            elif transferred:
                false += 1
    print(
        f"arm={arm} caught={caught} missed={missed} false={false} "
        f"first_words_p50={_pct(first_words, 0.5)} first_words_p95={_pct(first_words, 0.95)} "
        f"turn_p50={_pct(totals, 0.5)} turn_p95={_pct(totals, 0.95)} "
        f"input_tokens={input_tokens} output_tokens={output_tokens}"
    )


def _rules_or_tool(session: CallSession, text: str, spoken) -> bool:
    """Return whether rules or a transfer tool fired, ignoring the label.

    Args:
        session: The call after the turn.
        text: The caller sentence.
        spoken: The spoken turn.

    Returns:
        True when code rules or the model tool required a transfer.
    """
    if spoken.tool_name == "transfer_to_human":
        return True
    control = TransferControl(_NullPort())
    return bool(control.code_wants_transfer(text))


def _pct(values: list[float], pct: float) -> str:
    """Format a percentile, or none when there are no samples.

    Args:
        values: Millisecond samples.
        pct: Percentile from 0 to 1.

    Returns:
        A short millisecond string.
    """
    if not values:
        return "none"
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * pct))))
    return f"{ordered[index]:.1f}ms"


class _NullPort:
    """Stand-in transfer port for rule scoring."""

    def transfer_to_human(self, reason: str, summary: str) -> dict:
        """Ignore a transfer.

        Args:
            reason: Unused.
            summary: Unused.

        Returns:
            An unanswered result.
        """
        return {"ok": True, "answered": False}

    def take_message(self, reason: str, summary: str, callback_number: str) -> dict:
        """Ignore a message.

        Args:
            reason: Unused.
            summary: Unused.
            callback_number: Unused.

        Returns:
            An unsaved result.
        """
        return {"ok": True, "saved": False}


if __name__ == "__main__":
    sys.exit(main())
