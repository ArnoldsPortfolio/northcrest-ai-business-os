import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { checkoutNote, planFromQuery, planName, readProblem, requireStripeUrl, statusNote } from "./plan";

const here = path.dirname(fileURLToPath(import.meta.url));

describe("plan selection handoff", () => {
  it("reads the plan the pricing page puts in the query string", () => {
    expect(planFromQuery(new URLSearchParams("plan=tier_2"))).toBe("tier_2");
    expect(planFromQuery(new URLSearchParams("tier=tier_3"))).toBe("tier_3");
    expect(planFromQuery(new URLSearchParams("plan=enterprise"))).toBeNull();
    expect(planFromQuery(new URLSearchParams(""))).toBeNull();
    expect(planName("tier_1")).toBe("Starter");
    expect(planName("tier_2")).toBe("Growth");
    expect(planName("tier_3")).toBe("Pro");
    expect(planName("pilot")).toBe("Pilot");
  });

  it("explains checkout return and payment failure without opening an unsafe address", () => {
    expect(checkoutNote(new URLSearchParams("checkout=success"))).toMatch(/confirming the payment/);
    expect(checkoutNote(new URLSearchParams("checkout=cancel"))).toMatch(/canceled/);
    expect(statusNote("past_due")).toMatch(/payment failed/);
    expect(readProblem('{"detail":"Start a plan before opening billing."}')).toBe("Start a plan before opening billing.");
    expect(requireStripeUrl("https://checkout.stripe.test/c/1")).toMatch(/^https:\/\//);
    expect(() => requireStripeUrl("http://evil.test")).toThrow(/billing page/);
  });

  it("is linked from settings and finance and posts only the plan tier", () => {
    const panel = readFileSync(path.join(here, "PlanBillingPanel.tsx"), "utf8");
    const settings = readFileSync(path.resolve(here, "../../app/(desk)/settings/page.tsx"), "utf8");
    const planPage = readFileSync(path.resolve(here, "../../app/(desk)/settings/plan/page.tsx"), "utf8");
    const finance = readFileSync(path.resolve(here, "../invoicing/components/BillingScreen.tsx"), "utf8");
    expect(settings).toContain('href="/settings/plan"');
    expect(planPage).toContain("PlanBillingPanel");
    expect(finance).toContain("PlanBillingPanel");
    expect(panel).toContain("/v1/subscription/checkout");
    expect(panel).toContain("/v1/subscription/portal");
    expect(panel).toContain("plan_tier");
    expect(panel).not.toContain("tenant_id");
  });
});
