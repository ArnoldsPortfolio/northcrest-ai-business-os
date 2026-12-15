import { takeEvents } from "@/features/assistant/sse";
import type { Suggestion } from "@/features/assistant/types";
import { describe, expect, it } from "vitest";
import { decideCard } from "./desk-chat";

const card = {
  id: "sug-1",
  title: "Review quote",
  reason: "Waiting",
  prompt: "Review quote",
  actionKind: "open_quote_review",
  gateKind: "human_interrupt",
  moneyImpactAmount: "10.00",
  status: "proposed",
  dedupeKey: "quote:1",
} satisfies Suggestion;

describe("desk chat", () => {
  it("reads streamed reply events", () => {
    const first = takeEvents('data: {"delta":"Hello"}\n\n');
    const rest = takeEvents(`${first.rest}data: {"delta":" there"}\n\n`);
    expect(first.events[0]?.delta).toBe("Hello");
    expect(rest.events[0]?.delta).toBe(" there");
  });

  it("applies a suggestion card once", () => {
    const applied = decideCard([card], "sug-1", "applied");
    expect(applied[0]?.prompt).toContain("applied");
    expect(decideCard(applied, "sug-1", "dismissed")[0]?.prompt).toContain("applied");
  });
});
