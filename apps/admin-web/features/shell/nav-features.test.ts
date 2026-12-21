import { describe, expect, it } from "vitest";
import { ALL_FEATURES_ON, type FeatureFlags } from "../session/types";
import { featureForPage, mobileNavItems, navForRole } from "./nav";

const pilot: FeatureFlags = {
  ...ALL_FEATURES_ON,
  marketing: false,
  agents: false,
  teammates: false,
  prototype_features: false,
};

describe("plan feature nav", () => {
  it("hides marketing, agents, and teammates when those flags are off", () => {
    const nav = navForRole("owner", pilot);
    expect(nav.desk.map((item) => item.href)).toEqual(["/", "/dashboard"]);
    expect(nav.work.some((item) => item.href === "/marketing")).toBe(false);
    expect(nav.work.some((item) => item.href === "/mail")).toBe(true);
    expect(mobileNavItems("owner", pilot).map((item) => item.href)).toEqual(["/", "/mail", "/sales", "/dispatch"]);
  });

  it("keeps platform admin pages even on a lower plan", () => {
    const nav = navForRole("platform_admin", pilot);
    expect(nav.work.some((item) => item.href === "/quotas")).toBe(true);
    expect(nav.work.some((item) => item.href === "/observability")).toBe(true);
    expect(nav.work.some((item) => item.href === "/applications")).toBe(true);
    expect(nav.desk.some((item) => item.href === "/agents")).toBe(false);
  });

  it("maps direct links to the same flags the sidebar uses", () => {
    expect(featureForPage("/marketing")).toBe("marketing");
    expect(featureForPage("/agents/sales/chat")).toBe("agents");
    expect(featureForPage("/settings")).toBeNull();
  });
});
