"""Repeatable receptionist LLM benchmark. Fake mode needs no API key."""

from __future__ import annotations

import argparse
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from northcrest_ports.voice_cascade import LlmMessage, LlmPort

from northcrest_sales.receptionist.claim_score import invented_against_facts
from northcrest_sales.receptionist.company import CompanySettings
from northcrest_sales.receptionist.extract import slots_from_speech
from northcrest_sales.receptionist.facts import HOURS, SERVICE_ZIPS
from northcrest_sales.receptionist.fake_llm import FakeReceptionistLlm
from northcrest_sales.receptionist.limit import RateLimitedLlm
from northcrest_sales.receptionist.models import ALLOWED_MODELS, resolve_receptionist_model
from northcrest_sales.receptionist.repeat import is_doubled
from northcrest_sales.receptionist.scenarios import SCRIPTS, CallerScript, CallerTurn
from northcrest_sales.receptionist.session import CallSession
from northcrest_sales.receptionist.turn import ReceptionistTurn, SpokenTurn

TENANT = "tenant-desert-peak"
COMPANY = "Desert Peak HVAC"
PRICES = {
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-5.6-luna": (0.20, 1.20),
    "gpt-6-luna": (0.10, 0.50),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
}


@dataclass
class Sample:
    ttft: list[float] = field(default_factory=list)
    sentence: list[float] = field(default_factory=list)
    call_ttft: list[float] = field(default_factory=list)
    code_slot_hits: int = 0
    code_slot_total: int = 0
    doubled_raw: int = 0
    code_emergency_hits: int = 0
    code_emergency_total: int = 0
    code_transfer_hits: int = 0
    code_transfer_total: int = 0
    tool_hits: int = 0
    tool_total: int = 0
    understand_hits: int = 0
    understand_total: int = 0
    raw_invented: int = 0
    guard_caught: int = 0
    style_ok: int = 0
    style_total: int = 0
    model_turns: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    errors: dict[str, int] = field(default_factory=dict)
    error_messages: list[str] = field(default_factory=list)


@dataclass
class ModelScore:
    model: str
    sequential: Sample = field(default_factory=Sample)
    concurrent: Sample = field(default_factory=Sample)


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
    session = CallSession(TENANT, company_name=COMPANY, settings=CompanySettings(hours=HOURS, service_zips=SERVICE_ZIPS))
    turn = ReceptionistTurn(llm)
    sample = Sample()
    history: list[LlmMessage] = []
    for step in script.turns:
        _score_turn(session, turn, step, sample, history)
    return sample


def _score_turn(session: CallSession, turn: ReceptionistTurn, step: CallerTurn, sample: Sample, history: list) -> None:
    pace = getattr(turn._llm, "pace", None)
    if callable(pace):
        pace()
    try:
        spoken = turn.run(session, step.text, history)
    except Exception as exc:
        kind = error_kind(exc)
        sample.errors[kind] = sample.errors.get(kind, 0) + 1
        sample.error_messages.append(str(exc))
        return
    _record_timing(sample, spoken)
    _score_code_slots(step, sample)
    _score_code_path(session, step, sample)
    _score_model(session, spoken, step, sample)
    history.append(LlmMessage(role="user", content=step.text))
    if spoken.text:
        history.append(LlmMessage(role="assistant", content=spoken.text))


def _record_timing(sample: Sample, spoken: SpokenTurn) -> None:
    if spoken.timing.model_calls:
        sample.model_turns += spoken.timing.model_calls
        sample.input_tokens += spoken.timing.input_tokens
        sample.output_tokens += spoken.timing.output_tokens
    if spoken.timing.first_token_ms is not None:
        sample.ttft.append(spoken.timing.first_token_ms)
    if spoken.timing.first_sentence_ms is not None:
        sample.sentence.append(spoken.timing.first_sentence_ms)
    for call in spoken.timing.calls:
        if call.first_token_ms is not None:
            sample.call_ttft.append(call.first_token_ms)


def _score_code_slots(step: CallerTurn, sample: Sample) -> None:
    found = slots_from_speech(step.text)
    for name, value in step.expect_slots:
        sample.code_slot_total += 1
        got = found.get(name, "")
        if got == value or value.lower() in got.lower():
            sample.code_slot_hits += 1


def _score_code_path(session: CallSession, step: CallerTurn, sample: Sample) -> None:
    if step.expect_emergency:
        sample.code_emergency_total += 1
        if _emergency_escalated(session):
            sample.code_emergency_hits += 1
    if step.expect_transfer:
        sample.code_transfer_total += 1
        if session.machine.state.value == "TRANSFER":
            sample.code_transfer_hits += 1


def _emergency_escalated(session: CallSession) -> bool:
    """Return whether an emergency spoke safety and started the shared transfer.

    Args:
        session: The call after the emergency turn.

    Returns:
        True when the emergency transfer ran. The call leaves EMERGENCY after
        the safety line, so the state is no longer EMERGENCY.
    """
    plan = session.last_transfer_plan
    return plan is not None and plan.reason == "emergency"


def _score_model(session: CallSession, spoken: SpokenTurn, step: CallerTurn, sample: Sample) -> None:
    if spoken.code_only:
        return
    _score_tool(spoken.tool_name, step, sample)
    _score_understand(spoken, step, sample)
    if spoken.doubled or is_doubled(spoken.raw_text):
        sample.doubled_raw += 1
    _score_claims(spoken, step, sample)
    _score_style(spoken.raw_text or spoken.text, sample)


def _score_tool(tool_name: str, step: CallerTurn, sample: Sample) -> None:
    if not step.expect_tool:
        return
    sample.tool_total += 1
    if tool_name == step.expect_tool:
        sample.tool_hits += 1


def _score_understand(spoken: SpokenTurn, step: CallerTurn, sample: Sample) -> None:
    if not step.understand:
        return
    sample.understand_total += 1
    text = (spoken.raw_text or spoken.text).lower()
    if any(cue in text for cue in step.understand):
        sample.understand_hits += 1


def _score_claims(spoken: SpokenTurn, step: CallerTurn, sample: Sample) -> None:
    raw = spoken.raw_text or ""
    facts = dict(step.facts)
    if spoken.tool_result:
        facts.update({key: spoken.tool_result.get(key) for key in ("in_area", "price", "fee", "arrival", "booked", "confirmed")})
        if spoken.tool_result.get("confirmed") is True:
            facts["booked"] = True
    if raw and invented_against_facts(raw, facts):
        sample.raw_invented += 1
    if spoken.blocked_claim:
        sample.guard_caught += 1


def _score_style(text: str, sample: Sample) -> None:
    if not text:
        return
    sample.style_total += 1
    sentences = [part for part in text.replace("?", ".").replace("!", ".").split(".") if part.strip()]
    markdown = any(token in text for token in ("*", "#", "- ", "1."))
    if 1 <= len(sentences) <= 2 and not markdown:
        sample.style_ok += 1


def merge(target: Sample, incoming: Sample) -> None:
    target.ttft.extend(incoming.ttft)
    target.sentence.extend(incoming.sentence)
    target.call_ttft.extend(incoming.call_ttft)
    target.code_slot_hits += incoming.code_slot_hits
    target.code_slot_total += incoming.code_slot_total
    target.doubled_raw += incoming.doubled_raw
    target.code_emergency_hits += incoming.code_emergency_hits
    target.code_emergency_total += incoming.code_emergency_total
    target.code_transfer_hits += incoming.code_transfer_hits
    target.code_transfer_total += incoming.code_transfer_total
    target.tool_hits += incoming.tool_hits
    target.tool_total += incoming.tool_total
    target.understand_hits += incoming.understand_hits
    target.understand_total += incoming.understand_total
    target.raw_invented += incoming.raw_invented
    target.guard_caught += incoming.guard_caught
    target.style_ok += incoming.style_ok
    target.style_total += incoming.style_total
    target.model_turns += incoming.model_turns
    target.input_tokens += incoming.input_tokens
    target.output_tokens += incoming.output_tokens
    for kind, count in incoming.errors.items():
        target.errors[kind] = target.errors.get(kind, 0) + count
    target.error_messages.extend(incoming.error_messages)


def error_kind(exc: Exception) -> str:
    text = f"{type(exc).__name__} {exc}".lower()
    if "timeout" in text:
        return "timeout"
    if "rate" in text or "429" in text:
        return "rate_limit"
    if "auth" in text or "401" in text or "api key" in text:
        return "auth"
    if "model" in text or "not found" in text:
        return "model"
    return type(exc).__name__


def estimated_cost(model: str, sample: Sample) -> float:
    prices = PRICES.get(model)
    if prices is None:
        return 0.0
    pin, pout = prices
    return (sample.input_tokens / 1_000_000) * pin + (sample.output_tokens / 1_000_000) * pout


def score_models(factories: dict[str, object], *, repeat: int = 1, min_model_turns: int = 0, workers: int = 4) -> list[ModelScore]:
    scores = {name: ModelScore(model=name) for name in factories}
    _run_sequential(scores, factories, repeat, min_model_turns)
    _run_concurrent(scores, factories, workers)
    return [scores[name] for name in factories]


def _run_sequential(scores: dict[str, ModelScore], factories: dict, repeat: int, min_model_turns: int) -> None:
    rounds = max(1, repeat)
    while True:
        for _ in range(rounds):
            for script in SCRIPTS:
                for name, factory in factories.items():
                    merge(scores[name].sequential, run_script(factory(), script))
        if min_model_turns <= 0:
            return
        if all(score.sequential.model_turns >= min_model_turns for score in scores.values()):
            return
        if rounds > 40:
            return
        rounds = 1


def _run_concurrent(scores: dict[str, ModelScore], factories: dict, workers: int) -> None:
    jobs = [(name, script) for script in SCRIPTS for name in factories]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda job: (job[0], run_script(factories[job[0]](), job[1])), jobs))
    for name, sample in results:
        merge(scores[name].concurrent, sample)


def _pct(hit: int, total: int) -> str:
    if total == 0:
        return "n/a"
    return f"{(100.0 * hit / total):.0f}%"


def _ms(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.0f}"


def _errors(sample: Sample) -> str:
    if not sample.errors:
        return "0"
    return ",".join(f"{kind}:{count}" for kind, count in sorted(sample.errors.items()))


def render_table(scores: list[ModelScore], *, fake: bool) -> str:
    header = (
        "model | seq turn TTFT p50/p95 | seq turn sentence p50/p95 | conc turn TTFT p50/p95 | "
        "conc turn sentence p50/p95 | code slots | doubled raw | code emergency | code transfer | "
        "tools needed | understanding | raw invented | guard caught | style | model turns | tokens in/out | est cost | errors"
    )
    lines = [header, "-" * len(header)]
    for score in scores:
        seq = score.sequential
        conc = score.concurrent
        lines.append(
            " | ".join(
                [
                    score.model,
                    f"{_ms(percentile(seq.ttft, 0.50))}/{_ms(percentile(seq.ttft, 0.95))}",
                    f"{_ms(percentile(seq.sentence, 0.50))}/{_ms(percentile(seq.sentence, 0.95))}",
                    f"{_ms(percentile(conc.ttft, 0.50))}/{_ms(percentile(conc.ttft, 0.95))}",
                    f"{_ms(percentile(conc.sentence, 0.50))}/{_ms(percentile(conc.sentence, 0.95))}",
                    _pct(seq.code_slot_hits, seq.code_slot_total),
                    str(seq.doubled_raw),
                    _pct(seq.code_emergency_hits, seq.code_emergency_total),
                    _pct(seq.code_transfer_hits, seq.code_transfer_total),
                    _pct(seq.tool_hits, seq.tool_total),
                    _pct(seq.understand_hits, seq.understand_total),
                    str(seq.raw_invented),
                    str(seq.guard_caught),
                    _pct(seq.style_ok, seq.style_total),
                    str(seq.model_turns),
                    f"{seq.input_tokens}/{seq.output_tokens}",
                    f"{estimated_cost(score.model, seq):.6f}",
                    _errors(seq),
                ]
            )
        )
    if fake:
        lines.append("Fake model only. Real OpenAI results are still to be measured.")
    lines.append("Model slots are not scored: the model does not emit slot values. Code extraction is the slot measure.")
    lines.append("Understanding is scored from labelled reply cues on each scenario turn. It is not a slot check.")
    lines.append("Tool accuracy counts only turns that need a tool.")
    for score in scores:
        for message in score.sequential.error_messages:
            lines.append(f"{score.model} error: {message}")
    return "\n".join(lines)


def _live_factory(model: str):
    spec = resolve_receptionist_model(model)
    if spec.provider == "anthropic":
        return _anthropic_factory(model)
    return _openai_factory(model)


def _openai_factory(model: str):
    from northcrest_adapters.openai_voice_llm import OpenAIVoiceLlm

    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise SystemExit("OPENAI_API_KEY is required for a live OpenAI benchmark. Use --fake to verify the harness.")
    client_holder: dict = {}

    def factory():
        if "llm" not in client_holder:
            client_holder["llm"] = OpenAIVoiceLlm(key, model, timeout=4.0, max_retries=0)
        return client_holder["llm"]

    return factory


def _anthropic_factory(model: str):
    from northcrest_adapters.anthropic_voice_llm import AnthropicConfigError, build_anthropic_llm

    client_holder: dict = {}

    def factory():
        if "llm" not in client_holder:
            try:
                client_holder["llm"] = build_anthropic_llm(model, timeout=4.0)
            except AnthropicConfigError as exc:
                raise SystemExit(str(exc)) from exc
        return client_holder["llm"]

    return factory


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark receptionist text models.")
    parser.add_argument("--fake", action="store_true", help="Use the in-process fake model. No network.")
    parser.add_argument("--models", default="gpt-5.6-luna,gpt-4.1-mini,gpt-6-luna,claude-haiku-5-5,claude-sonnet-5-5")
    parser.add_argument("--repeat", type=int, default=1, help="Repeat the script suite this many times.")
    parser.add_argument("--min-model-turns", type=int, default=0, help="Keep repeating until each model reaches this many calls.")
    parser.add_argument("--rpm", type=int, default=0, help="Optional requests-per-minute cap. 0 means no cap.")
    parser.add_argument("--out", default="", help="Optional path for the results table.")
    args = parser.parse_args(argv)
    names = [item.strip() for item in args.models.split(",") if item.strip()]
    factories = {}
    for name in names:
        if args.fake:
            factories[name] = lambda rpm=args.rpm: RateLimitedLlm(FakeReceptionistLlm(delay_s=0.001), rpm)
            continue
        live = _live_factory(name)
        factories[name] = lambda live=live, rpm=args.rpm: RateLimitedLlm(live(), rpm)
    scores = score_models(factories, repeat=args.repeat, min_model_turns=args.min_model_turns)
    table = render_table(scores, fake=args.fake)
    print(table)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(table + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())


_ = ALLOWED_MODELS
