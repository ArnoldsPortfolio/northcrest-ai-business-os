"use client";

import type { Suggestion } from "../types";
import { choiceText, clickableSuggestions } from "../suggestion-choice";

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
    <div role="group" aria-label="Suggestions" className="flex flex-wrap gap-2">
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
    </div>
  );
}

function choose(suggestion: Suggestion, onChoose: (text: string) => void) {
  const text = choiceText(suggestion);
  if (!text) return;
  onChoose(text);
}
