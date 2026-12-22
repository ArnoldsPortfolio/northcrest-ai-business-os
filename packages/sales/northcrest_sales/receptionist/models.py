"""Receptionist text-model names. This setting is not ASSISTANT_MODEL."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReceptionistModel:
    name: str
    reasoning_effort: str | None
    note: str
    provider: str = "openai"
    thinking: str = ""
    effort: str = ""


# Verified against OpenAI model and deprecation pages on 2026-12-22.
# gpt-4.1-mini shuts down on 2027-01-14. gpt-6-luna is OpenAI's listed replacement.
# gpt-5.4-nano and gpt-4o-mini are deprecated, so they are not in this catalog.
ALLOWED_MODELS: dict[str, ReceptionistModel] = {
    "gpt-4.1-mini": ReceptionistModel(
        name="gpt-4.1-mini",
        reasoning_effort=None,
        note="Deprecated. API shutdown 2027-01-14. No reasoning step.",
    ),
    "gpt-5.6-luna": ReceptionistModel(
        name="gpt-5.6-luna",
        reasoning_effort="none",
        note="Current nano-tier GPT-5.6 model. reasoning_effort none keeps first-token latency down.",
    ),
    "gpt-6-luna": ReceptionistModel(
        name="gpt-6-luna",
        reasoning_effort="none",
        note="Current efficient model. Chat Completions tools require reasoning_effort none.",
    ),
    "claude-haiku-5-5": ReceptionistModel(
        name="claude-haiku-5-5",
        reasoning_effort=None,
        note="Claude Haiku 5.5. thinking disabled is accepted at high effort or lower.",
        provider="anthropic",
        thinking="disabled",
        effort="medium",
    ),
    "claude-sonnet-5-5": ReceptionistModel(
        name="claude-sonnet-5-5",
        reasoning_effort=None,
        note="Claude Sonnet 5.5. thinking disabled returns 400. between_tools turns off up-front thinking.",
        provider="anthropic",
        thinking="between_tools",
        effort="high",
    ),
}


DEFAULT_RECEPTIONIST_MODEL = "gpt-5.6-luna"


class UnknownReceptionistModel(ValueError):
    """The configured name is not a receptionist model. Nothing is substituted."""


def resolve_receptionist_model(name: str) -> ReceptionistModel:
    chosen = str(name or "").strip()
    found = ALLOWED_MODELS.get(chosen)
    if found is None:
        allowed = ", ".join(ALLOWED_MODELS)
        raise UnknownReceptionistModel(f"Unknown receptionist model {chosen!r}. Allowed: {allowed}")
    return found


def model_from_env(environ: dict[str, str] | None = None) -> ReceptionistModel:
    env = environ if environ is not None else {}
    if environ is None:
        import os

        env = dict(os.environ)
    raw = str(env.get("RECEPTIONIST_MODEL") or "").strip()
    if not raw:
        return resolve_receptionist_model(DEFAULT_RECEPTIONIST_MODEL)
    return resolve_receptionist_model(raw)
