import type { Suggestion } from "../types";
import { gateNote, moneyLabel } from "../view-models";

export function SuggestionCard({ suggestion }: { suggestion: Suggestion }) {
  const money = moneyLabel(suggestion.moneyImpactAmount);
  const note = gateNote(suggestion);
  return (
    <article className="rounded-2xl border border-line bg-paper p-3">
      <h3 className="text-sm font-medium text-ink">{suggestion.title}</h3>
      <p className="mt-1 text-xs text-muted">{suggestion.reason}</p>
      {money ? <p className="mt-2 text-xs font-medium text-ink">{money}</p> : null}
      {note ? <p className="mt-2 text-xs text-muted">{note}</p> : null}
    </article>
  );
}
