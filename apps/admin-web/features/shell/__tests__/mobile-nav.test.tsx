import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { MobileNav } from "../Sidebar";
import { MOBILE_NAV } from "../nav";

const path = vi.hoisted(() => ({ current: "/dashboard" }));

vi.mock("next/navigation", () => ({
  usePathname: () => path.current,
}));

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

function links(html: string): { href: string; current: boolean; text: string }[] {
  return [...html.matchAll(/<a\b([^>]*)>([\s\S]*?)<\/a>/g)].map((match) => {
    const attrs = match[1] ?? "";
    const href = attrs.match(/href="([^"]*)"/)?.[1] ?? "";
    const text = (match[2] ?? "").replace(/<[^>]+>/g, "").trim();
    return { href, current: attrs.includes('aria-current="page"'), text };
  });
}

describe("phone bottom bar", () => {
  it("lists the desk destinations and Workflows, in that order", () => {
    expect(MOBILE_NAV.map((item) => item.href)).toEqual(["/dashboard", "/agents", "/fleets", "/engineers", "/workflows"]);
    expect(MOBILE_NAV.map((item) => item.label)).toContain("Workflows");
  });

  it("renders a Workflows link and marks it active on the workflows route", () => {
    path.current = "/workflows";
    const bar = links(renderToStaticMarkup(<MobileNav />));
    expect(bar.map((link) => link.text)).toEqual(["Home", "Agents", "Fleets", "Engineers", "Workflows"]);
    expect(bar.find((link) => link.href === "/workflows")).toMatchObject({ current: true, text: "Workflows" });
    expect(bar.filter((link) => link.current).map((link) => link.href)).toEqual(["/workflows"]);
  });

  it("keeps Workflows active on a workflow detail route", () => {
    path.current = "/workflows/flow-1";
    const bar = links(renderToStaticMarkup(<MobileNav />));
    expect(bar.find((link) => link.href === "/workflows")?.current).toBe(true);
  });
});
