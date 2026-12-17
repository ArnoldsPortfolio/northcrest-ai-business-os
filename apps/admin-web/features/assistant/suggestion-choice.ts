import type { Suggestion } from "./types";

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
