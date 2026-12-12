export type TenantInfo = { id: string; name: string };

export type SessionInfo = {
  userName: string;
  role: string;
  /** Only tenants this session may act for. The switcher never lists anything else. */
  tenants: TenantInfo[];
  activeTenantId: string;
};
