import type { Suggestion } from "./types";

/** A tapped suggestion is a go-ahead. The agent's prompt tells it to begin the task on this prefix. */
export const START_NOW = "Start now: ";

/** The text a chip sends. It comes from the suggestion record, not from the reply body. */
export function choiceText(suggestion: Pick<Suggestion, "prompt" | "actionKind">): string | null {
  if (suggestion.actionKind === "show_clear") return null;
  const text = suggestion.prompt.trim();
  if (!text) return null;
  return text;
}

export function clickableSuggestions(suggestions: Suggestion[]): Suggestion[] {
  return suggestions.filter((suggestion) => choiceText(suggestion) !== null);
}
