import type { DashboardSource } from "@/features/shared/dashboard-source";
import { api } from "@/lib/api";
import type { InvoiceRow, LeadStamp, QuoteRow } from "./glance";
import { leadsToday, owedTotal, quotesOutTotal } from "./glance";
import type { GlanceAccess, GlancePort } from "./ports";

type RequestFn = <T>(path: string, init?: RequestInit) => Promise<T>;

export class ApiGlanceAdapter implements GlancePort {
  constructor(
    private readonly source: DashboardSource,
    private readonly request: RequestFn = api,
    private readonly now: () => Date = () => new Date(),
  ) {}

  async load(access: GlanceAccess) {
    const dash = await this.source.load();
    const leads = access.leads ? ((dash.leads as LeadStamp[] | undefined) ?? null) : null;
    if (!access.money) {
      return { leadsToday: leadsToday(leads, this.now()), quotesOut: null, owed: null };
    }
    const [quotes, invoices] = await Promise.all([
      this.request<{ items: QuoteRow[] }>("/v1/quotes").catch(() => null),
      this.request<{ items: InvoiceRow[] }>("/v1/invoices").catch(() => null),
    ]);
    return {
      leadsToday: leadsToday(leads, this.now()),
      quotesOut: quotes ? quotesOutTotal(quotes.items) : null,
      owed: invoices ? owedTotal(invoices.items) : null,
    };
  }
}
