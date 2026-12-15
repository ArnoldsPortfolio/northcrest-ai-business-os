import type { Suggestion } from "@/features/assistant/types";
import { describe, expect, it } from "vitest";
import { decideCard, nextReveal } from "./desk-chat";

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
  it("reveals a reply in chunks", () => {
    const once = nextReveal("", "Mock reply. You said: hi");
    const done = nextReveal(once, "Mock reply. You said: hi");
    expect(done).toBe("Mock reply. You said: hi");
  });

  it("applies a suggestion card once", () => {
    const applied = decideCard([card], "sug-1", "applied");
    expect(applied[0]?.prompt).toContain("applied");
    expect(decideCard(applied, "sug-1", "dismissed")[0]?.prompt).toContain("applied");
  });
});
