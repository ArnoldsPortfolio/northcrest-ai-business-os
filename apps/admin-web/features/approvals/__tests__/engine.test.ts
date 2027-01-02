import { describe, expect, it } from "vitest";
import { approvalDetails, approverLabel, gateLabel, hoursLeft, runState, workflowLabel } from "../engine";

describe("workflow approvals", () => {
  it("names every workflow and falls back to plain words", () => {
    expect(workflowLabel("lead_response")).toBe("Lead response");
    expect(workflowLabel("cash_inventory_compliance")).toBe("Cash, stock and licenses");
    expect(workflowLabel("some_new_flow")).toBe("Some new flow");
  });

  it("names gates in plain words", () => {
    expect(gateLabel("block_gate")).toBe("Block this number");
    expect(gateLabel("surcharge_gate")).toBe("Book an after-hours slot with a surcharge");
    expect(gateLabel("callout_gate")).toBe("Move a technician's jobs to others");
    expect(gateLabel("change_gate")).toBe("Approve a change order");
    expect(gateLabel("refund_gate")).toBe("Refund a payment or deposit");
    expect(gateLabel("writeoff_gate")).toBe("Write off a balance");
    expect(gateLabel("po_gate")).toBe("Po");
  });

  it("says who can answer", () => {
    expect(approverLabel(["owner", "admin"])).toBe("the owner or an admin");
    expect(approverLabel(["owner"])).toBe("the owner");
  });

  it("counts whole hours and never goes negative", () => {
    const now = new Date("2026-12-30T12:00:00Z");
    expect(hoursLeft("2026-12-30T14:30:00Z", now)).toBe(3);
    expect(hoursLeft("2026-12-29T12:00:00Z", now)).toBe(0);
    expect(hoursLeft("not a date", now)).toBeNull();
  });

  it("shows only text fields the run really has", () => {
    expect(approvalDetails({ name: "Pat", phone: "", service: "tune_up", message: "Noise", n: 3 })).toEqual([
      ["Customer", "Pat"],
      ["Service", "tune_up"],
      ["Message", "Noise"],
    ]);
  });

  it("labels run states", () => {
    expect(runState("waiting")).toEqual({ label: "Waiting on a person", tone: "wait" });
    expect(runState("odd_state").tone).toBe("quiet");
  });
});
