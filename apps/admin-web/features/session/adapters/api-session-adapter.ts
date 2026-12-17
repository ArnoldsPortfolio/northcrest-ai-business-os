import { forgetToken } from "@/features/native/push";
import { api } from "@/lib/api";
import type { SessionPort } from "../ports";
import type { SessionInfo } from "../types";

type MeDto = { full_name: string; role: string; tenant_id: string };
type SettingsDto = { name?: string };

export class ApiSessionAdapter implements SessionPort {
  async getSession(): Promise<SessionInfo> {
    const me = await api<MeDto>("/v1/me");
    const settings = await api<SettingsDto>("/v1/settings").catch((): SettingsDto => ({}));
    return {
      userName: me.full_name,
      role: me.role,
      tenants: [{ id: me.tenant_id, name: settings.name || "Your company" }],
      activeTenantId: me.tenant_id,
    };
  }

  /** The API binds one tenant per session and has no switch endpoint, so this only confirms the current one. */
  async selectTenant(tenantId: string): Promise<SessionInfo> {
    const session = await this.getSession();
    if (!session.tenants.some((tenant) => tenant.id === tenantId)) throw new Error("Not a tenant of this session");
    return session;
  }

  async signOut(): Promise<void> {
    await forgetToken();
    await api("/v1/session/logout", { method: "POST" });
  }
}
