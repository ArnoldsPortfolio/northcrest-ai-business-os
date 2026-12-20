import { describe, expect, it } from "vitest";
import { keepTiles, tilesFromPrompts, tilesFromSuggestions } from "../components/SuggestionTiles";

describe("suggestion tiles", () => {
  it("always gives List who needs a callback a subtitle", () => {
    const tiles = tilesFromPrompts(["List who needs a callback"]);
    expect(tiles[0]?.detail).toBeTruthy();
    const filled = keepTiles([], ["List who needs a callback", "Draft a quote", "Summarize my day"], [], 4);
    expect(filled.every((tile) => Boolean(tile.detail))).toBe(true);
  });

  it("drops a blank subtitle and a refused discount suggestion", () => {
    const tiles = tilesFromSuggestions(
      [
        {
          id: "1",
          title: "Draft discounted invoice for Jordan Hale",
          reason: "Save money.",
          actionKind: "follow_up",
          gateKind: "none",
          moneyImpactAmount: null,
          status: "proposed",
          dedupeKey: "a",
          prompt: "Draft discounted invoice for Jordan Hale",
        },
        {
          id: "2",
          title: "Add a follow-up task",
          reason: "",
          actionKind: "follow_up",
          gateKind: "none",
          moneyImpactAmount: null,
          status: "proposed",
          dedupeKey: "b",
          prompt: "Add a follow-up task",
        },
      ],
      4,
    );
    expect(tiles.map((tile) => tile.title)).toEqual(["Add a follow-up task"]);
    expect(tiles[0]?.detail).toBeTruthy();
  });
});
