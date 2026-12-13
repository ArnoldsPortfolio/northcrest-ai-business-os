import type { Suggestion } from "../types";
import { SuggestionList } from "./SuggestionList";

export function NextStepsStrip({ suggestions }: { suggestions: Suggestion[] }) {
  return (
    <section aria-label="Next steps" className="space-y-2">
      <h2 className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Next steps</h2>
      <SuggestionList suggestions={suggestions.slice(0, 3)} />
    </section>
  );
}
