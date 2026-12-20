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

  it("does not pad row 4 with a callback prompt after billing or a callback sweep", () => {
    const billing = keepTiles(
      [
        { id: "1", title: "List open invoices", detail: "See unpaid balances.", send: "List open invoices" },
        { id: "2", title: "Show recent payments", detail: "See money that came in.", send: "Show recent payments" },
        { id: "3", title: "Summarize unpaid balances", detail: "A short money recap.", send: "Summarize unpaid balances" },
      ],
      ["List who needs a callback", "Draft a quote", "Summarize my day"],
      ["Draft an invoice for Elena Brooks and show open invoices"],
      4,
      "Draft an invoice for Elena Brooks and show open invoices",
    );
    expect(billing.map((tile) => tile.title)).not.toContain("List who needs a callback");
    expect(billing.every((tile) => Boolean(tile.detail))).toBe(true);

    const sweep = keepTiles(
      [{ id: "1", title: "Show today's jobs", detail: "See open jobs.", send: "Show today's jobs" }],
      ["List who needs a callback", "Draft a quote", "Summarize my day"],
      ["check inbox, customers, jobs, and who needs a callback"],
      4,
      "check inbox, customers, jobs, and who needs a callback",
    );
    expect(sweep.map((tile) => tile.title)).not.toContain("List who needs a callback");
    expect(sweep.every((tile) => Boolean(tile.detail))).toBe(true);
  });
});
