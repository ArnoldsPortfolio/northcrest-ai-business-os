import { createPorts } from "@/lib/create-ports";
import { describe, expect, it, vi } from "vitest";
import { ApiSessionAdapter } from "./adapters/api-session-adapter";
import { MockSessionAdapter } from "./adapters/mock-session-adapter";

vi.mock("@/lib/api", () => ({ api: vi.fn() }));
import { api } from "@/lib/api";

describe("session tenants", () => {
  it("the API adapter exposes exactly the one tenant bound to the session cookie", async () => {
    vi.mocked(api).mockImplementation(async (path: string) =>
      path === "/v1/me" ? { full_name: "Jordan Hale", role: "owner", tenant_id: "t-1" } : { name: "Summit Peak HVAC & Plumbing" },
    );
    const session = await new ApiSessionAdapter().getSession();
    expect(session.tenants).toEqual([{ id: "t-1", name: "Summit Peak HVAC & Plumbing" }]);
    expect(session.activeTenantId).toBe("t-1");
    expect(session.planTier).toBe("pilot");
    expect(session.features.assistant).toBe(true);
    expect(session.avatarUrl).toBeNull();
  });

  it("refuses to select a tenant that is not in the session", async () => {
    vi.mocked(api).mockImplementation(async (path: string) =>
      path === "/v1/me" ? { full_name: "J", role: "owner", tenant_id: "t-1" } : {},
    );
    await expect(new ApiSessionAdapter().selectTenant("someone-else")).rejects.toThrow("Not a tenant");
    await expect(new MockSessionAdapter().selectTenant("someone-else")).rejects.toThrow("Not a tenant");
  });

  it("keeps the personal photo url from the profile payload", async () => {
    vi.mocked(api).mockImplementation(async (path: string) =>
      path === "/v1/me"
        ? { full_name: "Jordan Hale", role: "owner", tenant_id: "t-1", avatar_url: "/v1/account/avatar?v=4" }
        : { name: "Summit Peak HVAC & Plumbing" },
    );
    expect((await new ApiSessionAdapter().getSession()).avatarUrl).toBe("/v1/account/avatar?v=4");
  });

  it("falls back to a generic name when settings cannot load", async () => {
    vi.mocked(api).mockImplementation(async (path: string) => {
      if (path === "/v1/me") return { full_name: "J", role: "owner", tenant_id: "t-1" };
      throw new Error("500");
    });
    expect((await new ApiSessionAdapter().getSession()).tenants[0].name).toBe("Your company");
  });

  it("mock switching only moves between the session's own tenants", async () => {
    const adapter = new MockSessionAdapter();
    const start = await adapter.getSession();
    expect(start.tenants).toHaveLength(2);
    const next = await adapter.selectTenant(start.tenants[1].id);
    expect(next.activeTenantId).toBe(start.tenants[1].id);
    await adapter.selectTenant(start.tenants[0].id);
  });
});

describe("port wiring", () => {
  it("serves seeded mock adapters only when asked, and the API otherwise", () => {
    expect(createPorts("mock").mock).toBe(true);
    expect(createPorts(undefined).mock).toBe(false);
    expect(createPorts("anything").mock).toBe(false);
  });
});
