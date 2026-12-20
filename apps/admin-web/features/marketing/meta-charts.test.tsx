// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { describe, expect, it } from "vitest";
import { MetaCharts } from "./MetaCharts";

const daily = [
  { day: "2026-12-19", spend: "40.00", impressions: 4000, clicks: 80, leads: 2 },
  { day: "2026-12-20", spend: "10.00", impressions: 1000, clicks: 20, leads: 0 },
];

function show(points: typeof daily) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  act(() => createRoot(host).render(<MetaCharts daily={points} currency="USD" />));
  return host;
}

describe("Meta charts", () => {
  it("draws one chart for each measure with totals and a text description", () => {
    const host = show(daily);
    expect(host.querySelectorAll("figure")).toHaveLength(4);
    for (const label of ["Spend", "Clicks", "Impressions", "Leads (Meta)"]) expect(host.textContent).toContain(label);
    expect(host.textContent).toContain("Total $50.00");
    expect(host.textContent).toContain("Total 100");
    expect(host.querySelector("svg")?.getAttribute("aria-label")).toContain("12/19 to 12/20");
  });

  it("says so when there is nothing to chart", () => {
    const host = show([]);
    expect(host.textContent).toContain("No daily results");
    expect(host.querySelectorAll("svg")).toHaveLength(0);
  });
});
