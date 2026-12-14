"use client";

import { choiceText, clickableSuggestions } from "../suggestion-choice";
import type { Suggestion } from "../types";

export function SuggestionChips({
  suggestions,
  disabled,
  onChoose,
}: {
  suggestions: Suggestion[];
  disabled: boolean;
  onChoose: (text: string) => void;
}) {
  const choices = clickableSuggestions(suggestions);
  if (choices.length === 0) return null;
  return (
    <fieldset aria-label="Suggestions" className="m-0 flex min-w-0 flex-wrap gap-2 border-0 p-0">
      {choices.map((suggestion) => (
        <button
          key={suggestion.id || suggestion.dedupeKey}
          type="button"
          disabled={disabled}
          className="rounded-full border border-line bg-paper px-3 py-1 text-left text-sm text-ink hover:bg-ink/5 disabled:opacity-50"
          onClick={() => choose(suggestion, onChoose)}
        >
          {suggestion.title}
        </button>
      ))}
    </fieldset>
  );
}

function choose(suggestion: Suggestion, onChoose: (text: string) => void) {
  const text = choiceText(suggestion);
  if (!text) return;
  onChoose(text);
}
