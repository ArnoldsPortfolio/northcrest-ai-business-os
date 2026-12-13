import type { Suggestion } from "../types";
import { SuggestionCard } from "./SuggestionCard";

export function SuggestionList({ suggestions }: { suggestions: Suggestion[] }) {
  if (suggestions.length === 0) {
    return (
      <article className="rounded-2xl border border-dashed border-line p-3">
        <h3 className="text-sm font-medium text-ink">Nothing needs you right now</h3>
        <p className="mt-1 text-xs text-muted">You could review agent error rates on the Agents page when you have a minute.</p>
      </article>
    );
  }
  return (
    <ul className="space-y-2">
      {suggestions.map((suggestion) => (
        <li key={suggestion.id || suggestion.dedupeKey}>
          <SuggestionCard suggestion={suggestion} />
        </li>
      ))}
    </ul>
  );
}
