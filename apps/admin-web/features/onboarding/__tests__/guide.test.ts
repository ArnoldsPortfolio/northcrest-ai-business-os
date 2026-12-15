import { describe, expect, it } from "vitest";
import { type GuideStep, stepStateLabel, visibleGuide } from "../guide-view";

const STEPS: GuideStep[] = [
  { id: "company", label: "Confirm your company", detail: "", state: "pending", href: "/onboarding", action: "Confirm", internal: false },
  { id: "rls", label: "Row-level security is on", detail: "", state: "done", href: "/settings", action: "Open", internal: true },
];

describe("setup guide", () => {
  it("names done and pending in plain words", () => {
    expect(stepStateLabel("done")).toBe("Done");
    expect(stepStateLabel("pending")).toBe("Pending");
  });

  it("hides internal checks from an owner and keeps them for a platform admin", () => {
    expect(visibleGuide(STEPS, "owner").map((step) => step.id)).toEqual(["company"]);
    expect(visibleGuide(STEPS, "platform_admin").map((step) => step.id)).toEqual(["company", "rls"]);
  });
});
