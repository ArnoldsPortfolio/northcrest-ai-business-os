"use client";

import { choiceText, clickableSuggestions } from "../suggestion-choice";
import type { Suggestion } from "../types";

export type SuggestionTile = { id: string; title: string; detail?: string; send: string };

/** Each real suggestion becomes one tile. The tile sends the structured prompt, not the reply text. */
export function tilesFromSuggestions(suggestions: Suggestion[], limit = 4, alreadySent: readonly string[] = []): SuggestionTile[] {
  const started = new Set(alreadySent.map((body) => body.trim()));
  return clickableSuggestions(suggestions)
    .map((suggestion) => ({
      id: suggestion.id || suggestion.dedupeKey,
      title: suggestion.title,
      detail: suggestion.reason?.trim() || FALLBACK_DETAIL,
      send: choiceText(suggestion) ?? suggestion.title,
    }))
    .filter((tile) => !started.has(tile.send) && !BLOCKED.test(`${tile.title} ${tile.detail ?? ""}`))
    .slice(0, limit);
}

const PROMPT_DETAIL: Record<string, string> = {
  "List who needs a callback": "See who is waiting on a call from you.",
  "Draft a quote": "Start a draft quote from the details you already have.",
  "Summarize my day": "A short recap of today's jobs, leads, and follow-ups.",
  "Show today's jobs": "See which jobs are still open today.",
  "List open invoices": "See which invoices still have a balance.",
  "Check unread messages": "See what is waiting in the inbox.",
};

const GOAL_FALLBACKS = [
  "Summarize my day",
  "Show today's jobs",
  "List open invoices",
  "Check unread messages",
  "List who needs a callback",
  "Draft a quote",
] as const;

const FALLBACK_DETAIL = "A next step you can tap to keep going.";
const BLOCKED =
  /\b(discount\w*|% off|refund\w*|change (the )?price|sign (the )?contract|draft(?:ing)? .{0,24}contracts?|delete (the |his |her |their |any |old )?(records?|contacts?|leads?|customers?))\b/i;

/** Starter prompts are plain strings. Each tile still gets a non-empty subtitle. */
export function tilesFromPrompts(prompts: readonly string[]): SuggestionTile[] {
  return prompts.map((prompt) => ({
    id: prompt,
    title: prompt,
    detail: PROMPT_DETAIL[prompt] ?? FALLBACK_DETAIL,
    send: prompt,
  }));
}

/** Keeps tiles on screen: real suggestions first, then starter prompts not yet asked, up to `limit`. */
export function keepTiles(
  tiles: SuggestionTile[],
  prompts: readonly string[],
  alreadySent: readonly string[] = [],
  limit = 4,
  goal = "",
): SuggestionTile[] {
  if (tiles.length >= limit) return tiles.slice(0, limit);
  const asked = new Set(alreadySent.map((body) => body.trim()));
  const used = new Set(tiles.map((tile) => tile.title));
  const blob = `${goal} ${alreadySent.join(" ")} ${tiles.map((tile) => tile.title).join(" ")}`.toLowerCase();
  const pool = [...new Set([...prompts, ...GOAL_FALLBACKS])];
  const extra = tilesFromPrompts(pool).filter((tile) => {
    if (asked.has(tile.send.trim()) || used.has(tile.title)) return false;
    return aligned(tile.title, blob);
  });
  return [...tiles, ...extra].slice(0, limit);
}

function aligned(title: string, blob: string): boolean {
  const lower = title.toLowerCase();
  if (lower.includes("callback") && /\b(callback|invoice|payment|balance)\b/.test(blob)) return false;
  if (lower.includes("quote") && /\b(invoice|payment)\b/.test(blob)) return false;
  if (blob.includes(lower)) return false;
  return true;
}

/** Slim rows stacked on top of each other: one line for the title, one small line for why. */
export function SuggestionTiles({
  tiles,
  disabled,
  onChoose,
}: {
  tiles: SuggestionTile[];
  disabled: boolean;
  onChoose: (text: string) => void;
}) {
  if (tiles.length === 0) return null;
  return (
    <section aria-label="Suggestions" className="flex flex-col gap-2">
      {tiles.map((tile) => (
        <button
          key={tile.id}
          type="button"
          disabled={disabled}
          onClick={() => onChoose(tile.send)}
          className="glass-tile flex w-full min-w-0 flex-col justify-center gap-0.5 rounded-full px-5 py-2.5 text-left transition-transform duration-200 hover:-translate-y-0.5 disabled:opacity-50 motion-reduce:transition-none"
        >
          <span className="truncate text-sm font-medium leading-snug text-ink">{tile.title}</span>
          {tile.detail ? <span className="truncate text-xs text-muted">{tile.detail}</span> : null}
        </button>
      ))}
    </section>
  );
}
