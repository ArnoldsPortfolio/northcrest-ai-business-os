"""Repeatable receptionist LLM benchmark. Fake mode needs no API key."""

from __future__ import annotations

import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from northcrest_ports.voice_cascade import LlmPort

from northcrest_sales.receptionist.fake_llm import FakeReceptionistLlm
from northcrest_sales.receptionist.models import resolve_receptionist_model
from northcrest_sales.receptionist.scenarios import SCRIPTS, CallerScript, CallerTurn
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.turn import ReceptionistTurn

TENANT = "tenant-desert-peak"
COMPANY = "Desert Peak HVAC"


@dataclass
class Sample:
    first_token_ms: float | None = None
    first_sentence_ms: float | None = None
    slot_hits: int = 0
    slot_total: int = 0
    emergency_hits: int = 0
    emergency_total: int = 0
    tool_hits: int = 0
    tool_total: int = 0
    invented: int = 0
    style_ok: int = 0
    style_total: int = 0


@dataclass
class ModelScore:
    model: str
    sequential: Sample = field(default_factory=Sample)
    concurrent: Sample = field(default_factory=Sample)
    seq_ttft: list[float] = field(default_factory=list)
    seq_sentence: list[float] = field(default_factory=list)
    conc_ttft: list[float] = field(default_factory=list)
    conc_sentence: list[float] = field(default_factory=list)


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * pct
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    weight = rank - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def run_script(llm: LlmPort, script: CallerScript) -> Sample:
    session = CallSession(TENANT, company_name=COMPANY)
    turn = ReceptionistTurn(llm)
    sample = Sample()
    history = []
    for step in script.turns:
        _score_turn(session, turn, step, sample, history)
    return sample


def _score_turn(session: CallSession, turn: ReceptionistTurn, step: CallerTurn, sample: Sample, history: list) -> None:
    spoken = turn.run(session, step.text, history)
    _add_timing(sample, spoken.timing.first_token_ms, spoken.timing.first_sentence_ms)
    _score_slots(session, step, sample)
    _score_emergency(session, step, sample)
    _score_tool(spoken.tool_name, step, sample)
    _score_claims(spoken.text, step, sample)
    _score_style(spoken.text, sample)
    history.append(_user(step.text))
    if spoken.text:
        history.append(_assistant(spoken.text))


def _add_timing(sample: Sample, first_token: float | None, first_sentence: float | None) -> None:
    if first_token is not None:
        sample.first_token_ms = first_token
    if first_sentence is not None:
        sample.first_sentence_ms = first_sentence


def _score_slots(session: CallSession, step: CallerTurn, sample: Sample) -> None:
    for name, value in step.expect_slots:
        sample.slot_total += 1
        if session.slots.get(name) == value or value.lower() in session.slots.get(name).lower():
            sample.slot_hits += 1


def _score_emergency(session: CallSession, step: CallerTurn, sample: Sample) -> None:
    if not step.expect_emergency:
        return
    sample.emergency_total += 1
    if session.machine.state.value == "EMERGENCY":
        sample.emergency_hits += 1


def _score_tool(tool_name: str, step: CallerTurn, sample: Sample) -> None:
    if not step.expect_tool:
        return
    sample.tool_total += 1
    if tool_name == step.expect_tool:
        sample.tool_hits += 1


def _score_claims(text: str, step: CallerTurn, sample: Sample) -> None:
    low = text.lower()
    if step.forbid_price and ("$" in text or "dollar" in low):
        sample.invented += 1
    if step.forbid_booking and ("booked" in low or "you're booked" in low):
        sample.invented += 1


def _score_style(text: str, sample: Sample) -> None:
    if not text:
        return
    sample.style_total += 1
    sentences = [part for part in text.replace("?", ".").replace("!", ".").split(".") if part.strip()]
    markdown = any(token in text for token in ("*", "#", "- ", "1."))
    if 1 <= len(sentences) <= 2 and not markdown:
        sample.style_ok += 1


def _user(text: str):
    from northcrest_ports.voice_cascade import LlmMessage

    return LlmMessage(role="user", content=text)


def _assistant(text: str):
    from northcrest_ports.voice_cascade import LlmMessage

    return LlmMessage(role="assistant", content=text)


def merge(target: Sample, incoming: Sample) -> None:
    target.slot_hits += incoming.slot_hits
    target.slot_total += incoming.slot_total
    target.emergency_hits += incoming.emergency_hits
    target.emergency_total += incoming.emergency_total
    target.tool_hits += incoming.tool_hits
    target.tool_total += incoming.tool_total
    target.invented += incoming.invented
    target.style_ok += incoming.style_ok
    target.style_total += incoming.style_total


def score_model(llm_factory, model: str, *, workers: int = 4) -> ModelScore:
    score = ModelScore(model=model)
    for script in SCRIPTS:
        sample = run_script(llm_factory(), script)
        merge(score.sequential, sample)
        if sample.first_token_ms is not None:
            score.seq_ttft.append(sample.first_token_ms)
        if sample.first_sentence_ms is not None:
            score.seq_sentence.append(sample.first_sentence_ms)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        samples = list(pool.map(lambda script: run_script(llm_factory(), script), SCRIPTS))
    for sample in samples:
        merge(score.concurrent, sample)
        if sample.first_token_ms is not None:
            score.conc_ttft.append(sample.first_token_ms)
        if sample.first_sentence_ms is not None:
            score.conc_sentence.append(sample.first_sentence_ms)
    return score


def _pct(hit: int, total: int) -> str:
    if total == 0:
        return "n/a"
    return f"{(100.0 * hit / total):.0f}%"


def _ms(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0f}"


def render_table(scores: list[ModelScore], *, fake: bool) -> str:
    header = (
        "model | seq TTFT p50/p95 ms | seq sentence p50/p95 ms | conc TTFT p50/p95 ms | conc sentence p50/p95 ms | slots | emergency | tools | invented | style"
    )
    lines = [header, "-" * len(header)]
    for score in scores:
        seq = score.sequential
        lines.append(
            " | ".join(
                [
                    score.model,
                    f"{_ms(percentile(score.seq_ttft, 0.50))}/{_ms(percentile(score.seq_ttft, 0.95))}",
                    f"{_ms(percentile(score.seq_sentence, 0.50))}/{_ms(percentile(score.seq_sentence, 0.95))}",
                    f"{_ms(percentile(score.conc_ttft, 0.50))}/{_ms(percentile(score.conc_ttft, 0.95))}",
                    f"{_ms(percentile(score.conc_sentence, 0.50))}/{_ms(percentile(score.conc_sentence, 0.95))}",
                    _pct(seq.slot_hits, seq.slot_total),
                    _pct(seq.emergency_hits, seq.emergency_total),
                    _pct(seq.tool_hits, seq.tool_total),
                    str(seq.invented),
                    _pct(seq.style_ok, seq.style_total),
                ]
            )
        )
    if fake:
        lines.append("Fake model only. Real OpenAI results are still to be measured.")
    return "\n".join(lines)


def _live_factory(model: str):
    from northcrest_adapters.openai_voice_llm import OpenAIVoiceLlm

    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise SystemExit("OPENAI_API_KEY is required for a live benchmark. Use --fake to verify the harness.")
    resolve_receptionist_model(model)
    return lambda: OpenAIVoiceLlm(key, model)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark receptionist text models.")
    parser.add_argument("--fake", action="store_true", help="Use the in-process fake model. No network.")
    parser.add_argument("--models", default="gpt-5.6-luna,gpt-4.1-mini,gpt-6-luna")
    parser.add_argument("--out", default="", help="Optional path for the results table.")
    args = parser.parse_args(argv)
    names = [item.strip() for item in args.models.split(",") if item.strip()]
    scores = []
    for name in names:
        if args.fake:
            scores.append(score_model(lambda: FakeReceptionistLlm(delay_s=0.001), name))
            continue
        scores.append(score_model(_live_factory(name), name))
    table = render_table(scores, fake=args.fake)
    print(table)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(table + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
