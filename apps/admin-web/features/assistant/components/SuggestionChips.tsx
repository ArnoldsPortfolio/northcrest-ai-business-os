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
    <fieldset aria-label="Suggestions" className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0">
      {choices.map((suggestion) => (
        <button
          key={suggestion.id || suggestion.dedupeKey}
          type="button"
          disabled={disabled}
          className="w-full min-w-0 truncate rounded-full border border-ink/15 bg-ink/10 px-4 py-2 text-left text-sm text-ink disabled:opacity-50"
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
