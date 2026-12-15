import { api } from "@/lib/api";

export type DashboardDto = {
  counts: { leads: number; open_jobs: number; quotes_waiting: number; open_escalations: number };
  metrics: MetricDto[];
  activity: ActivityDto[];
  leads?: { created_at: string }[];
};

export type MetricDto = {
  agent_key: string;
  display_name: string;
  sector: string;
  status: string;
  tasks_run: number | string;
  success_rate: number | string;
  error_rate: number | string;
  latency_ms: number | string;
  cost_amount: number | string;
  tokens: number | string;
  handoffs: number | string;
  escalations: number | string;
  last_activity: string;
};

export type ActivityDto = {
  id: string;
  sector: string;
  actor_kind: string;
  actor_name: string;
  summary: string;
  status: string;
  created_at: string;
};

const CACHE_MS = 2000;

/** Read-only view of GET /v1/dashboard. The tenant comes from the session cookie on the proxy, never from here. */
export class DashboardSource {
  private cached: { at: number; value: Promise<DashboardDto> } | null = null;

  constructor(private readonly now: () => number = Date.now) {}

  load(): Promise<DashboardDto> {
    const current = this.cached;
    if (current && this.now() - current.at < CACHE_MS) return current.value;
    const value = api<DashboardDto>("/v1/dashboard");
    this.cached = { at: this.now(), value };
    value.catch(() => {
      if (this.cached?.value === value) this.cached = null;
    });
    return value;
  }
}
