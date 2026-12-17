import { afterEach, describe, expect, it, vi } from "vitest";
import type { PushPlugin } from "./bridge";

const calls: { path: string; body: string }[] = [];
vi.mock("@/lib/api", () => ({
  api: vi.fn(async (path: string, init?: RequestInit) => {
    calls.push({ path, body: String(init?.body ?? "") });
    return {};
  }),
}));

const { forgetToken, listen, saveToken, turnOn } = await import("./push");

function fakeStorage() {
  const data = new Map<string, string>();
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => data.set(key, value),
    removeItem: (key: string) => data.delete(key),
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
  calls.length = 0;
});

describe("push", () => {
  it("saves the phone token and forgets it on sign-out", async () => {
    vi.stubGlobal("window", { localStorage: fakeStorage() });
    await saveToken("abc123");
    expect(calls[0]).toEqual({ path: "/v1/devices", body: JSON.stringify({ token: "abc123", platform: "ios" }) });
    await forgetToken();
    expect(calls[1]).toEqual({ path: "/v1/devices/remove", body: JSON.stringify({ token: "abc123" }) });
    await forgetToken();
    expect(calls).toHaveLength(2);
  });
  it("registers the token it is given and opens only safe screens when tapped", async () => {
    vi.stubGlobal("window", { localStorage: fakeStorage() });
    const handlers: Record<string, (value: never) => void> = {};
    const plugin = {
      addListener: vi.fn(async (name: string, fn: (value: never) => void) => {
        handlers[name] = fn;
        return { remove: vi.fn(async () => undefined) };
      }),
    } as unknown as PushPlugin;
    const open = vi.fn();
    const stop = await listen(plugin, open);
    handlers.registration({ value: "tok" } as never);
    handlers.pushNotificationActionPerformed({ notification: { data: { href: "/sales" } } } as never);
    handlers.pushNotificationActionPerformed({ notification: { data: { href: "https://evil.example" } } } as never);
    expect(open).toHaveBeenCalledTimes(1);
    expect(open).toHaveBeenCalledWith("/sales");
    expect(calls[0].path).toBe("/v1/devices");
    stop();
  });
  it("registers only when the person allows notifications", async () => {
    const make = (receive: string) =>
      ({ requestPermissions: vi.fn(async () => ({ receive })), register: vi.fn(async () => undefined) }) as unknown as PushPlugin;
    const allowed = make("granted");
    expect(await turnOn(allowed)).toBe(true);
    expect(allowed.register).toHaveBeenCalled();
    const denied = make("denied");
    expect(await turnOn(denied)).toBe(false);
    expect(denied.register).not.toHaveBeenCalled();
  });
});
