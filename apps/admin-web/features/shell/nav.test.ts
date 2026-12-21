import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { AGENT_APPROVALS, DESK_NAV, WORK_NAV, isActive, mobileNavItems } from "./nav";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");

describe("mobile nav", () => {
  it("keeps four main places, in thumb order, that exist in the desk nav", () => {
    expect(mobileNavItems("owner").map((item) => item.href)).toEqual(["/", "/mail", "/sales", "/dispatch"]);
    expect(mobileNavItems("technician").length).toBe(4);
  });
});

describe("desk nav", () => {
  it("opens on Home and keeps Calendar on /dispatch", () => {
    expect(DESK_NAV[0]).toMatchObject({ href: "/", label: "Home" });
    expect(DESK_NAV.map((item) => item.label)).toEqual(["Home", "Command Center", "Agents", "Teammates"]);
    expect(WORK_NAV.map((item) => item.label)).toContain("Calendar");
    expect(WORK_NAV.find((item) => item.label === "Calendar")?.href).toBe("/dispatch");
    expect(WORK_NAV.some((item) => item.label === "Approvals")).toBe(false);
    expect(AGENT_APPROVALS).toMatchObject({ href: "/approvals", label: "Agent approvals" });
    expect(WORK_NAV.map((item) => item.href)).toEqual(expect.arrayContaining(["/invoices", "/feedback"]));
    expect(WORK_NAV.find((item) => item.href === "/feedback")?.label).toBe("Feedback");
    expect(WORK_NAV.some((item) => item.href === "/insights" || item.href === "/vendors")).toBe(false);
    const labels = [...DESK_NAV, ...WORK_NAV].map((item) => item.label);
    for (const label of ["Fleets", "Engineers", "Workflows", "Reviews", "Pipeline", "Dispatch", "Assistant"]) {
      expect(labels).not.toContain(label);
    }
    expect(isActive("/dashboard", "/")).toBe(false);
    expect(isActive("/", "/")).toBe(true);
    const fleets = readFileSync(path.join(root, "app/(desk)/fleets/page.tsx"), "utf8");
    const engineers = readFileSync(path.join(root, "app/(desk)/engineers/page.tsx"), "utf8");
    const dispatch = readFileSync(path.join(root, "app/(desk)/dispatch/page.tsx"), "utf8");
    expect(fleets).toContain('redirect("/agents")');
    expect(engineers).toContain('redirect("/teammates")');
    expect(dispatch).toContain("DispatchBoard");
    expect(dispatch).not.toContain("redirect");
  });
});
