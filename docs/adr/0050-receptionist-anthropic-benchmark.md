# ADR 0050: Anthropic models in the receptionist benchmark

Date: 2026-12-22
Status: Proposed — waiting for Arnold's review

## Context

The receptionist benchmark compared OpenAI models only. The owner wants tool-use accuracy first, then speed, and asked to run Claude beside the OpenAI models through the same LLM port. Live calls stay on the configured receptionist model.

## Decision

- `AnthropicVoiceLlm` implements `LlmPort` with streaming Messages API version `2026-10-21`.
- Supported ids are `claude-haiku-5-5` and `claude-sonnet-5-5`, verified against Anthropic's model pages on 2026-12-22.
- Haiku 5.5 sends `thinking: {type: disabled}` and `effort: medium`. Sonnet 5.5 rejects `disabled`, so it sends `thinking: {type: between_tools}` and `effort: high`. That is the documented way to turn off up-front thinking on Sonnet 5.5.
- The follow-up after a tool result sends the assistant `tool_use` blocks and a matching `tool_result`.
- `cancel()` closes the open stream.
- The key comes only from `ANTHROPIC_API_KEY`. A missing key raises `AnthropicConfigError`. A rejected key raises `AnthropicAuthError`.
- The default receptionist model stays `gpt-5.6-luna`. This change does not switch live calls to Claude.
- Sonnet 5.5 is listed by Anthropic as active legacy. Sonnet 5.6 is the current Sonnet. This benchmark uses the id the owner named.

## Consequences

- A live mixed run needs both `OPENAI_API_KEY` and `ANTHROPIC_API_KEY`.
- The live Claude comparison has not been measured in this change.
