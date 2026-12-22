export type TenantInfo = { id: string; name: string };

export type FeatureFlags = {
  assistant: boolean;
  command_center: boolean;
  email: boolean;
  calendar: boolean;
  sales: boolean;
  customers: boolean;
  feedback: boolean;
  finance: boolean;
  marketing: boolean;
  agents: boolean;
  teammates: boolean;
  prototype_features: boolean;
};

export const ALL_FEATURES_ON: FeatureFlags = {
  assistant: true,
  command_center: true,
  email: true,
  calendar: true,
  sales: true,
  customers: true,
  feedback: true,
  finance: true,
  marketing: true,
  agents: true,
  teammates: true,
  prototype_features: true,
};

export type SessionInfo = {
  userName: string;
  role: string;
  /** Desk path of this person's photo, or null when they have not added one. */
  avatarUrl: string | null;
  /** Only tenants this session may act for. The switcher never lists anything else. */
  tenants: TenantInfo[];
  activeTenantId: string;
  planTier: string;
  features: FeatureFlags;
};
