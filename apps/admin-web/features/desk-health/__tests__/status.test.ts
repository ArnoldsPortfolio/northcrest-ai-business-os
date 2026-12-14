import { afterEach, describe, expect, it, vi } from "vitest";
import { GET } from "../../../app/api/health/route";
import { DeskHealth } from "../status";

const LEAKS = ["budget_vm", "neon", "hosting", "hetzner", "digitalocean", "aurora"];

describe("desk health", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("prefers a version, then a commit, then dev", () => {
    expect(DeskHealth.fromEnv({ NORTHCREST_VERSION: "1.4.0", RAILWAY_GIT_COMMIT_SHA: "abc" }).body()).toEqual({
      ok: true,
      version: "1.4.0",
    });
    expect(DeskHealth.fromEnv({ VERCEL_GIT_COMMIT_SHA: "def456" }).body().version).toBe("def456");
    expect(DeskHealth.fromEnv({}).body()).toEqual({ ok: true, version: "dev" });
  });

  it("returns 200 with no infra details and no auth", async () => {
    vi.stubEnv("NORTHCREST_VERSION", "desk-1");
    vi.stubEnv("VERCEL_GIT_COMMIT_SHA", "");
    vi.stubEnv("RAILWAY_GIT_COMMIT_SHA", "");
    const response = GET();
    expect(response.status).toBe(200);
    expect(response.headers.get("cache-control")).toBe("no-store");
    const body = await response.json();
    expect(body).toEqual({ ok: true, version: "desk-1" });
    const text = JSON.stringify(body);
    for (const leak of LEAKS) expect(text).not.toContain(leak);
  });
});
