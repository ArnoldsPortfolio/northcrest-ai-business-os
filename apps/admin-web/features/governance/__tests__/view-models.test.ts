import { canGovern, documentsInPriority, verdictLines } from "@/features/governance/view-models";
import { describe, expect, it } from "vitest";

describe("governance desk", () => {
  it("lets only the owner change policy", () => {
    expect(canGovern("owner")).toBe(true);
    expect(canGovern("dispatcher")).toBe(false);
    expect(canGovern("technician")).toBe(false);
  });

  it("orders the constitution before a charter", () => {
    const ordered = documentsInPriority([
      { kind: "charter", title: "charters/intake.md", agent_key: "intake", priority: 90, body: "charter" },
      { kind: "constitution", title: "CONSTITUTION.md", agent_key: "", priority: 10, body: "constitution" },
    ]);
    expect(ordered.map((row) => row.kind)).toEqual(["constitution", "charter"]);
  });

  it("shows verifier verdicts as trace lines", () => {
    const lines = verdictLines([{ verdict: "block", action_kind: "refund", reasons: "needs a person", agent_key: "payments" }]);
    expect(lines).toEqual(["block payments refund: needs a person"]);
  });
});
