import { describe, expect, it, vi } from "vitest";
import { GET } from "../../../app/api/backend/[...path]/route";
import { DeskProxyAllowlist } from "../allowlist";

const allow = new DeskProxyAllowlist();

function request(search = "") {
  return {
    method: "GET",
    nextUrl: { search },
    headers: { get: () => null },
    arrayBuffer: async () => new ArrayBuffer(0),
  };
}

describe("desk proxy allowlist", () => {
  it("builds /health and /v1 targets and drops an empty segment", () => {
    expect(allow.target("http://127.0.0.1:8000/", ["health"], "")).toBe("http://127.0.0.1:8000/health");
    expect(allow.target("http://127.0.0.1:8000", ["", "v1", "session", "login"], "")).toBe("http://127.0.0.1:8000/v1/session/login");
    expect(allow.target("http://127.0.0.1:8000", ["v1", "workflows"], "?limit=8")).toBe("http://127.0.0.1:8000/v1/workflows?limit=8");
  });

  it("refuses docs, redoc, openapi, and anything outside /v1", () => {
    const blocked = [
      ["docs"],
      ["redoc"],
      ["openapi.json"],
      ["health", "live"],
      ["v2", "me"],
      ["v1"],
      ["v1", "..", "docs"],
      ["v1", "session", "login.json"],
      [],
    ];
    for (const path of blocked) {
      expect(allow.target("http://127.0.0.1:8000", path, "")).toBeNull();
    }
  });
});

describe("desk proxy route", () => {
  it("returns 404 for non-allowlisted paths and does not call upstream", async () => {
    const fetchImpl = vi.fn();
    vi.stubGlobal("fetch", fetchImpl);
    for (const path of [["docs"], ["redoc"], ["openapi.json"], ["v1", "..", "openapi.json"]]) {
      const response = await GET(request() as never, { params: Promise.resolve({ path }) });
      expect(response.status).toBe(404);
      expect(await response.json()).toEqual({ detail: "Not found" });
    }
    expect(fetchImpl).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });

  it("forwards an allowlisted path", async () => {
    const fetchImpl = vi.fn(async (_url: string) => ({
      status: 200,
      headers: { get: (name: string) => (name === "content-type" ? "application/json" : null) },
      arrayBuffer: async () => new TextEncoder().encode('{"ok":true}').buffer,
    }));
    vi.stubGlobal("fetch", fetchImpl);
    const response = await GET(request() as never, { params: Promise.resolve({ path: ["v1", "me"] }) });
    expect(response.status).toBe(200);
    const called = String(fetchImpl.mock.calls[0]?.[0]);
    expect(called.endsWith("/v1/me")).toBe(true);
    vi.unstubAllGlobals();
  });
});
