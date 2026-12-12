import type { SessionInfo } from "./types";

export interface SessionPort {
  getSession(): Promise<SessionInfo>;
  /** Asks the server side to switch. Rejects when the id is not one of the session's tenants. */
  selectTenant(tenantId: string): Promise<SessionInfo>;
  signOut(): Promise<void>;
}
