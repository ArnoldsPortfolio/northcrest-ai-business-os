"use client";

import { START_NOW, choiceText, clickableSuggestions } from "../suggestion-choice";
import type { Suggestion } from "../types";

export type SuggestionTile = { id: string; title: string; detail?: string; send: string };

/** Each real suggestion becomes one tile. The tile sends the structured prompt, not the reply text. */
export function tilesFromSuggestions(suggestions: Suggestion[], limit = 3, alreadySent: readonly string[] = []): SuggestionTile[] {
  const started = new Set(alreadySent.map((body) => body.trim()));
  return clickableSuggestions(suggestions)
    .map((suggestion) => ({
      id: suggestion.id || suggestion.dedupeKey,
      title: suggestion.title,
      detail: suggestion.reason || undefined,
      send: `${START_NOW}${choiceText(suggestion) ?? suggestion.title}`,
    }))
    .filter((tile) => !started.has(tile.send))
    .slice(0, limit);
}

/** Starter prompts are plain strings. They become tiles with no detail line. */
export function tilesFromPrompts(prompts: readonly string[]): SuggestionTile[] {
  return prompts.map((prompt) => ({ id: prompt, title: prompt, send: prompt }));
}

/** Keeps tiles on screen: real suggestions first, then starter prompts not yet asked, up to `limit`. */
export function keepTiles(
  tiles: SuggestionTile[],
  prompts: readonly string[],
  alreadySent: readonly string[] = [],
  limit = 3,
): SuggestionTile[] {
  if (tiles.length >= limit) return tiles.slice(0, limit);
  const asked = new Set(alreadySent.map((body) => body.trim()));
  const used = new Set(tiles.map((tile) => tile.title));
  const extra = tilesFromPrompts(prompts).filter((tile) => !asked.has(tile.send.trim()) && !used.has(tile.title));
  return [...tiles, ...extra].slice(0, limit);
}

export function SuggestionTiles({
  tiles,
  disabled,
  onChoose,
  narrow = false,
}: {
  tiles: SuggestionTile[];
  disabled: boolean;
  onChoose: (text: string) => void;
  /** One tile per row, for a narrow side panel. */
  narrow?: boolean;
}) {
  if (tiles.length === 0) return null;
  return (
    <section
      aria-label="Suggestions"
      className={narrow ? "grid grid-cols-1 gap-3" : "grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"}
    >
      {tiles.map((tile) => (
        <button
          key={tile.id}
          type="button"
          disabled={disabled}
          onClick={() => onChoose(tile.send)}
          className={`glass-tile flex flex-col justify-between gap-3 rounded-3xl p-5 text-left ${tile.detail ? "min-h-28" : "min-h-20"} transition-transform duration-200 hover:-translate-y-0.5 disabled:opacity-50 motion-reduce:transition-none`}
        >
          <span className="text-base font-medium leading-snug text-ink">{tile.title}</span>
          {tile.detail ? <span className="line-clamp-2 text-sm text-muted">{tile.detail}</span> : null}
        </button>
      ))}
    </section>
  );
}
