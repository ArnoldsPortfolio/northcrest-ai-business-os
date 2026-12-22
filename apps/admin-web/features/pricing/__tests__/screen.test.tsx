import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import PricingPage from "@/app/pricing/page";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { PricingScreen } from "../components/PricingScreen";

const featureDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const appDir = path.resolve(featureDir, "../../app");

describe("public pricing page", () => {
  it("shows the offer, the objections, and only live account links", () => {
    const html = renderToStaticMarkup(createElement(PricingScreen));
    expect(html).toContain("Flat monthly pricing. Unlimited seats.");
    expect(html).toContain("$129");
    expect(html).toContain("$249");
    expect(html).toContain("$449");
    expect(html).toContain("$899+/mo");
    expect(html).toContain("Most popular");
    expect(html).toContain("Best for small 1–5 truck shops");
    expect(html).toContain("Can I switch and still keep QuickBooks?");
    expect(html).toContain("Can I keep the shop phone number?");
    expect(html).toContain("Do I have to sign an annual contract?");
    expect(html).toContain("Are unlimited seats a per-tech charge in disguise?");
    expect(html).toContain("What counts as one company?");
    expect(html).toContain('href="/signup"');
    expect(html).toContain('href="/get-started"');
    expect(html).toContain('href="/login"');
    expect(html).not.toMatch(/href="https?:/);
    expect(html).not.toMatch(/\btenant\b/i);
    expect(html).not.toMatch(/\bpilot\b/i);
    expect(html).not.toContain("/checkout");
  });

  it("lives outside the desk shell, so a visitor is not sent to sign in", () => {
    const page = readFileSync(path.join(appDir, "pricing/page.tsx"), "utf8");
    const screen = readFileSync(path.join(featureDir, "components/PricingScreen.tsx"), "utf8");
    expect(page).toContain("PricingScreen");
    expect(page).not.toContain("redirect");
    expect(screen).not.toContain("SessionProvider");
    expect(screen).not.toContain('replace("/login")');
    expect(readFileSync(path.join(appDir, "(desk)/layout.tsx"), "utf8")).not.toContain("pricing");
    const markup = renderToStaticMarkup(createElement(PricingPage));
    expect(markup).toContain("Unlimited seats");
  });
});
