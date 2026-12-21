export type RailwayStatus = {
  status: string;
  deployment_id?: string;
  created_at?: string;
};

export type HealthBlock = {
  version: string;
  commit: string;
  environment: string;
  uptime_seconds: number;
  railway: RailwayStatus;
};

export type SignupRow = {
  name: string;
  slug: string;
  plan_tier: string;
  created_at: string;
};

export type UsageCompany = {
  name: string;
  plan_tier: string;
  tokens_today: number;
  tokens_month: number;
  emails_month: number;
  sms_month: number;
  voice_minutes_month: number;
  caps: {
    daily_token_limit: number;
    monthly_token_limit: number;
    monthly_email_limit: number;
    monthly_sms_limit: number;
    monthly_voice_minute_limit: number;
  };
};

export type FunnelBlock = {
  tenants_by_tier: Record<string, number>;
  recent_signups: SignupRow[];
  usage: {
    tokens_today: number;
    tokens_month: number;
    emails_month: number;
    sms_month: number;
    voice_minutes_month: number;
    companies: UsageCompany[];
  };
};

export type SmsBlock = {
  inbound: number;
  outbound: number;
  delivered: number;
  blocked: number;
  failed: number;
  reminders_sent: number;
  reminders_failed: number;
  quiet_hours_deferred: number;
  reminder_holds: number;
  feedback_count: number;
  feedback_average: number | null;
};

export type LogRow = {
  id: string;
  category: string;
  level: string;
  service: string;
  source: string;
  message: string;
  status_code: number | null;
  duration_ms: number | null;
  status: string;
  summary: Record<string, unknown>;
  created_at: string;
};

export type ObservabilityPayload = {
  health: HealthBlock;
  funnel: FunnelBlock;
  sms: SmsBlock;
  errors: {
    count_24h: number;
    count_7d: number;
    recent: LogRow[];
    runs: LogRow[];
  };
  retention_days: number;
};

export const LEVELS = ["", "info", "warning", "error"] as const;
export const CATEGORIES = ["", "api", "worker", "scheduler", "webhook"] as const;
