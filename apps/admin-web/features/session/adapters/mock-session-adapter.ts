import type { SessionPort } from "../ports";
import type { SessionInfo } from "../types";

const TENANTS = [
  { id: "tenant-summit-peak", name: "Summit Peak HVAC & Plumbing" },
  { id: "tenant-ridgeline", name: "Ridgeline Plumbing Co." },
];

export const mockSessionState = { activeTenantId: TENANTS[0].id };

export class MockSessionAdapter implements SessionPort {
  async getSession(): Promise<SessionInfo> {
    return { userName: "Jordan Hale", role: "owner", tenants: TENANTS, activeTenantId: mockSessionState.activeTenantId };
  }

  async selectTenant(tenantId: string): Promise<SessionInfo> {
    if (!TENANTS.some((tenant) => tenant.id === tenantId)) throw new Error("Not a tenant of this session");
    mockSessionState.activeTenantId = tenantId;
    return this.getSession();
  }

  async signOut(): Promise<void> {}
}
