import { describe, expect, it } from "vitest";
import { comparisonGroups, modulesFor, planById, priceAmount, priceNote, usageLine } from "../offer";

describe("published plans", () => {
  it("prices Starter, Growth, Pro, and Enterprise from the approved offer", () => {
    expect(priceAmount(planById("starter"))).toBe("$129");
    expect(priceNote(planById("starter"))).toBe("per month");
    expect(priceAmount(planById("growth"))).toBe("$249");
    expect(priceAmount(planById("pro"))).toBe("$449");
    expect(priceAmount(planById("enterprise"))).toBe("Custom");
    expect(priceNote(planById("enterprise"))).toBe("$899+/mo");
    expect(planById("growth").popular).toBe(true);
    expect(planById("starter").popular).toBe(false);
  });

  it("stacks modules from Starter through Enterprise", () => {
    expect(modulesFor("starter")).toEqual([
      "assistant",
      "command_center",
      "email",
      "calendar",
      "sales",
      "customers",
      "feedback",
      "finance",
    ]);
    expect(modulesFor("growth")).toEqual([...modulesFor("starter"), "teammates", "marketing"]);
    expect(modulesFor("pro")).toEqual([...modulesFor("growth"), "receptionist", "studio", "workflows", "approvals", "governance"]);
    expect(modulesFor("enterprise")).toEqual([...modulesFor("pro"), "sla", "onboarding", "multi_brand", "custom_usage"]);
  });

  it("prints the approved usage caps", () => {
    expect(usageLine(planById("starter"))).toBe("200 SMS, 500 emails, 3M AI tokens (250K/day), 100 voice min/mo");
    expect(usageLine(planById("growth"))).toBe("500 SMS, 2,000 emails, 8M AI tokens (500K/day), 400 voice min/mo");
    expect(usageLine(planById("pro"))).toBe("1,500 SMS, 5,000 emails, 20M AI tokens (1M/day), 1,000 voice min/mo");
    expect(usageLine(planById("enterprise"))).toBe("Custom usage bundles");
  });

  it("sends self-serve plans to signup and Enterprise to get started", () => {
    for (const id of ["starter", "growth", "pro"] as const) {
      expect(planById(id).cta).toEqual({ label: "Create account", href: "/signup" });
    }
    expect(planById("enterprise").cta).toEqual({ label: "Talk with us", href: "/get-started" });
  });

  it("marks modules and caps in the comparison grid", () => {
    const groups = comparisonGroups();
    const modules = groups[0]?.rows ?? [];
    const usage = groups[1]?.rows ?? [];
    const cell = (rows: typeof modules, id: string, index: number) => rows.find((row) => row.id === id)?.cells[index]?.text;

    expect(cell(modules, "finance", 0)).toBe("Included");
    expect(cell(modules, "marketing", 0)).toBe("Not included");
    expect(cell(modules, "marketing", 1)).toBe("Included");
    expect(cell(modules, "receptionist", 1)).toBe("Not included");
    expect(cell(modules, "receptionist", 2)).toBe("Included");
    expect(cell(modules, "multi_brand", 2)).toBe("Not included");
    expect(cell(modules, "multi_brand", 3)).toBe("Included");

    expect(cell(usage, "sms", 0)).toBe("200");
    expect(cell(usage, "sms", 1)).toBe("500");
    expect(cell(usage, "sms", 2)).toBe("1,500");
    expect(cell(usage, "sms", 3)).toBe("Custom");
    expect(cell(usage, "emails", 0)).toBe("500");
    expect(cell(usage, "emails", 1)).toBe("2,000");
    expect(cell(usage, "emails", 2)).toBe("5,000");
    expect(cell(usage, "tokens", 0)).toBe("3,000,000");
    expect(cell(usage, "tokens", 1)).toBe("8,000,000");
    expect(cell(usage, "tokens", 2)).toBe("20,000,000");
    expect(cell(usage, "tokens_day", 0)).toBe("250,000");
    expect(cell(usage, "tokens_day", 1)).toBe("500,000");
    expect(cell(usage, "tokens_day", 2)).toBe("1,000,000");
    expect(cell(usage, "voice", 0)).toBe("100");
    expect(cell(usage, "voice", 1)).toBe("400");
    expect(cell(usage, "voice", 2)).toBe("1,000");
    expect(cell(usage, "seats", 0)).toBe("Unlimited");
    expect(cell(usage, "entities", 0)).toBe("1");
    expect(cell(usage, "entities", 3)).toBe("Custom");
    expect(cell(usage, "brands", 0)).toBe("1");
    expect(cell(usage, "billing", 0)).toBe("Month to month");
    expect(cell(usage, "billing", 3)).toBe("Custom agreement");
    expect(cell(usage, "export", 2)).toBe("One click");
  });
});
