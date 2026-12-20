import { describe, expect, it } from "vitest";
import { type MetaReport, adCount, adMoney, adPercent, returnNotice, salesCostPerLead, syncedLabel } from "./metaAds";

describe("Meta ads helpers", () => {
  it("shows money in the ad account's currency and a dash when there is nothing", () => {
    expect(adMoney("60.00", "USD")).toBe("$60.00");
    expect(adMoney("60.00", "CAD")).toContain("60.00");
    expect(adMoney(null, "USD")).toBe("—");
    expect(adMoney("abc", "USD")).toBe("—");
    expect(adMoney("5", "")).toBe("$5.00");
    expect(adMoney("5", "NOPE")).toBe("5.00");
  });

  it("formats rates and counts", () => {
    expect(adPercent("1.86")).toBe("1.86%");
    expect(adPercent(null)).toBe("—");
    expect(adCount(7000)).toBe("7,000");
  });

  it("explains what happened after Meta sent the person back", () => {
    expect(returnNotice("connected")).toContain("connected");
    expect(returnNotice("cancelled")).toContain("not connected");
    expect(returnNotice("failed")).toContain("could not be connected");
    expect(returnNotice(null)).toBe("");
  });

  it("says when results were last pulled", () => {
    const now = new Date("2026-12-20T12:00:00Z");
    expect(syncedLabel(null, now)).toBe("not pulled yet");
    expect(syncedLabel("2026-12-20T11:59:30Z", now)).toBe("just now");
    expect(syncedLabel("2026-12-20T11:30:00Z", now)).toBe("30 min ago");
    expect(syncedLabel("2026-12-20T07:00:00Z", now)).toBe("5 h ago");
    expect(syncedLabel("2026-12-17T12:00:00Z", now)).toBe("3 d ago");
  });

  it("finds the Sales cost per lead by campaign name, ignoring case", () => {
    const report = {
      ratios: [{ campaign: "water heater promo", spend: "60.00", leads: 3, cost_per_lead: "20.00", cac: null, roas: null }],
    } as unknown as MetaReport;
    expect(salesCostPerLead(report, "Water Heater Promo")).toBe("20.00");
    expect(salesCostPerLead(report, "Other")).toBeNull();
  });
});
