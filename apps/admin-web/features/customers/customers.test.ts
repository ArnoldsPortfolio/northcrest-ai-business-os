import { describe, expect, it } from "vitest";
import { SAMPLE_CUSTOMERS, balanceNote, dollars, lastSeen, matches } from "./customers";

describe("customers helpers", () => {
  it("formats money and balances in plain words", () => {
    expect(dollars("1850")).toBe("$1,850");
    expect(balanceNote("850")).toBe("$850 owed");
    expect(balanceNote("0")).toBe("Paid up");
    expect(lastSeen(null)).toBe("—");
  });
  it("searches by name, email and phone digits", () => {
    const [avery] = SAMPLE_CUSTOMERS;
    expect(matches(avery, "")).toBe(true);
    expect(matches(avery, "AVERY")).toBe(true);
    expect(matches(avery, "avery@example")).toBe(true);
    expect(matches(avery, "702 555 0142")).toBe(true);
    expect(matches(avery, "nobody")).toBe(false);
  });
});
