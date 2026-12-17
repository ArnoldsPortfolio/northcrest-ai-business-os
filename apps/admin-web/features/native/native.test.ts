import { afterEach, describe, expect, it, vi } from "vitest";
import { hrefFromTap, isNativeApp, pushPlugin, safeHref } from "./bridge";

afterEach(() => vi.unstubAllGlobals());

describe("native bridge", () => {
  it("is off in a normal browser", () => {
    vi.stubGlobal("window", {});
    expect(isNativeApp()).toBe(false);
    expect(pushPlugin()).toBeNull();
  });
  it("is on inside the iPhone app and finds the push plugin", () => {
    const plugin = { register: vi.fn() };
    vi.stubGlobal("window", { Capacitor: { isNativePlatform: () => true, Plugins: { PushNotifications: plugin } } });
    expect(isNativeApp()).toBe(true);
    expect(pushPlugin()).toBe(plugin);
  });
  it("only opens screens inside this app", () => {
    expect(safeHref("/sales")).toBe("/sales");
    expect(safeHref("/settings/texting?x=1")).toBe("/settings/texting?x=1");
    for (const bad of ["https://evil.example", "//evil.example", "javascript:alert(1)", "sales", "/\\evil", 5, undefined, null]) {
      expect(safeHref(bad)).toBeNull();
    }
  });
  it("reads where a tapped notification should go", () => {
    expect(hrefFromTap({ notification: { data: { href: "/sales" } } })).toBe("/sales");
    expect(hrefFromTap({ notification: { data: { href: "https://evil.example" } } })).toBeNull();
    expect(hrefFromTap({ notification: {} })).toBeNull();
  });
});
