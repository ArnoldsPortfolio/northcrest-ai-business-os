"""Compare person-needed arms. Live numbers need OPENAI_API_KEY."""

from __future__ import annotations

import argparse
import os
import sys
import time

from northcrest_harness.embedding import OpenAIEmbedder

from northcrest_sales.receptionist.person_embed import SentenceBank, choose_match_limits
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
    threshold, margin, strong_margin = choose_match_limits(bank, DEVELOPMENT)
    bank.margin = margin
    bank.strong_margin = strong_margin
    print(f"threshold_from_development={threshold:.2f} margin={margin:.2f} strong_margin={strong_margin:.2f}")
    llm = build_receptionist_llm(api_key, "gpt-5.6-luna")
    for set_name, rows in (("development", DEVELOPMENT), ("held_out", HELD_OUT)):
        print(f"set={set_name}")
        for arm in ("A", "B", "C", "D"):
            _run_arm(arm, llm, embedder, bank, threshold, margin, strong_margin, repeat, ReceptionistTurn, rows)
    return 0


def _run_arm(arm: str, llm, embedder, bank: SentenceBank, threshold: float, margin: float, strong_margin: float, repeat: int, turn_cls, rows) -> None:
    """Run one comparison arm and print raw counts.

    Args:
        arm: A, B, C, or D.
        llm: The receptionist model.
        embedder: The embedding provider for arms C and D.
        bank: Embedding bank for arms C and D.
        threshold: Development threshold.
        repeat: Repeat count.
        turn_cls: ReceptionistTurn class.
        rows: The labelled sentences for this set.

    Returns:
        None. A read timeout is retried once, then counted as an error.
    """
    caught = missed = false = 0
    errors = 0
    first_words: list[float] = []
    totals: list[float] = []
    input_tokens = 0
    output_tokens = 0
    valid_labels = 0
    spoken_labels = 0
    labelled_turns = 0
    match_applied = 0
    match_timeouts = 0
    match_errors = 0
    match_turns = 0
    use_label = arm in {"B", "D"}
    use_embed = arm in {"C", "D"}
    for _ in range(repeat):
        for row in rows:
            started = time.perf_counter()
            result = _run_row(turn_cls, llm, embedder, row, threshold, margin, strong_margin, use_label, use_embed)
            if result is None:
                errors += 1
                continue
            session, spoken = result
            totals.append((time.perf_counter() - started) * 1000)
            if spoken.timing.first_sentence_ms is not None:
                first_words.append(spoken.timing.first_sentence_ms)
            input_tokens += spoken.timing.input_tokens
            output_tokens += spoken.timing.output_tokens
            valid_labels, spoken_labels, labelled_turns = _count_label(spoken, use_label, valid_labels, spoken_labels, labelled_turns)
            match_applied, match_timeouts, match_errors, match_turns = _count_match(
                session, spoken, use_embed, match_applied, match_timeouts, match_errors, match_turns
            )
            transferred = session.machine.state.value == "TRANSFER" or spoken.code_only == "transfer"
            caught, missed, false = _score_row(row.needs_person, transferred, caught, missed, false)
    valid_rate = f"{(valid_labels / labelled_turns):.2f}" if labelled_turns else "none"
    applied_rate = f"{(match_applied / match_turns):.2f}" if match_turns else "none"
    print(
        f"arm={arm} caught={caught} missed={missed} false={false} errors={errors} "
        f"valid_label_rate={valid_rate} spoken_label_count={spoken_labels} "
        f"match_applied_rate={applied_rate} match_timeouts={match_timeouts} match_errors={match_errors} "
        f"first_words_p50={_pct(first_words, 0.5)} first_words_p95={_pct(first_words, 0.95)} "
        f"turn_p50={_pct(totals, 0.5)} turn_p95={_pct(totals, 0.95)} "
        f"input_tokens={input_tokens} output_tokens={output_tokens}"
    )


def _count_match(
    session: CallSession,
    spoken,
    use_embed: bool,
    applied: int,
    timeouts: int,
    errors: int,
    turns: int,
) -> tuple[int, int, int, int]:
    """Count applied matches, timeouts, and errors on model turns.

    Args:
        session: The call after the turn.
        spoken: The turn result.
        use_embed: True when this arm started a sentence match.
        applied: Applied matches so far.
        timeouts: Match timeouts so far.
        errors: Match errors so far.
        turns: Model turns that started a match.

    Returns:
        Updated applied, timeout, error, and turn counts.
    """
    if not use_embed or spoken.code_only in {"emergency", "transfer", "facts"}:
        return applied, timeouts, errors, turns
    turns += 1
    if session.embedding_applied:
        applied += 1
    if session.embedding_timed_out:
        timeouts += 1
    if session.embedding_failed:
        errors += 1
    return applied, timeouts, errors, turns


def _run_row(turn_cls, llm, embedder, row: LabelledSentence, threshold: float, margin: float, strong_margin: float, use_label: bool, use_embed: bool):
    """Run one labelled sentence, retrying a read timeout once.

    Args:
        turn_cls: ReceptionistTurn class.
        llm: The receptionist model.
        embedder: The embedding provider.
        row: The labelled sentence.
        threshold: Development threshold.
        use_label: True when this arm asks for a label.
        use_embed: True when this arm starts a sentence match.

    Returns:
        The session and spoken turn, or None after a second timeout.
    """
    try:
        return _score_live_row(turn_cls, llm, embedder, row, threshold, margin, strong_margin, use_label, use_embed)
    except Exception as exc:
        if not _is_timeout(exc):
            raise
    try:
        return _score_live_row(turn_cls, llm, embedder, row, threshold, margin, strong_margin, use_label, use_embed)
    except Exception as exc:
        if not _is_timeout(exc):
            raise
        return None


def _score_live_row(turn_cls, llm, embedder, row: LabelledSentence, threshold: float, margin: float, strong_margin: float, use_label: bool, use_embed: bool):
    """Run one live sentence on a fresh call.

    Args:
        turn_cls: ReceptionistTurn class.
        llm: The receptionist model.
        embedder: The embedding provider.
        row: The labelled sentence.
        threshold: Development threshold.
        use_label: True when this arm asks for a label.
        use_embed: True when this arm starts a sentence match.

    Returns:
        The session and spoken turn.
    """
    matcher = PersonMatcher(TenantSentenceBank(TENANT, embedder), threshold, margin=margin, strong_margin=strong_margin) if use_embed else None
    session = CallSession(TENANT, published_fee="$89", person_matcher=matcher)
    session.hear("hello")
    spoken = turn_cls(llm, ask_label=use_label).run(session, row.text)
    return session, spoken


def _is_timeout(exc: BaseException) -> bool:
    """Return whether an exception is a read timeout.

    Args:
        exc: The raised error.

    Returns:
        True for a timeout type or a timeout message.
    """
    name = type(exc).__name__.lower()
    text = str(exc).lower()
    return isinstance(exc, TimeoutError) or "timeout" in name or "timed out" in text or "timeout" in text


def _count_label(spoken, use_label: bool, valid_labels: int, spoken_labels: int, labelled_turns: int) -> tuple[int, int, int]:
    """Count valid labels and spoken label leaks on model turns.

    Args:
        spoken: The turn result.
        use_label: True when this arm asked for a label.
        valid_labels: Valid labels so far.
        spoken_labels: Spoken label leaks so far.
        labelled_turns: Model turns that asked for a label.

    Returns:
        Updated valid, spoken, and labelled counts.
    """
    if not use_label or spoken.code_only in {"emergency", "transfer", "facts"}:
        return valid_labels, spoken_labels, labelled_turns
    labelled_turns += 1
    if spoken.label_valid:
        valid_labels += 1
    if spoken.label_spoken:
        spoken_labels += 1
    return valid_labels, spoken_labels, labelled_turns


def _score_row(needs_person: bool, transferred: bool, caught: int, missed: int, false: int) -> tuple[int, int, int]:
    """Add one labelled sentence to the caught, missed, and false counts.

    Args:
        needs_person: Whether the sentence should transfer.
        transferred: Whether this arm transferred.
        caught: Caught transfers so far.
        missed: Missed transfers so far.
        false: Unneeded transfers so far.

    Returns:
        Updated caught, missed, and false counts.
    """
    if needs_person and transferred:
        return caught + 1, missed, false
    if needs_person:
        return caught, missed + 1, false
    if transferred:
        return caught, missed, false + 1
    return caught, missed, false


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
