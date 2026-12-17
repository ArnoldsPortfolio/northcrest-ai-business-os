"use client";

import { PageHeader } from "@/components/page-header";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";
import type { PayableFilter, ReceivableFilter, Section } from "../types";
import { AddSupplierSheet } from "./AddSupplierSheet";
import { AutomationsPanel } from "./AutomationsPanel";
import { Notice } from "./bits";
import { CashTimeline } from "./CashTimeline";
import { FocusList } from "./FocusList";
import { InvoiceSheet } from "./InvoiceSheet";
import { NewInvoiceSheet } from "./NewInvoiceSheet";
import { PayablesTable } from "./PayablesTable";
import { ReceivablesTable } from "./ReceivablesTable";
import { ReviewQueue } from "./ReviewQueue";
import { SummaryCards } from "./SummaryCards";
import { SupplierSheet } from "./SupplierSheet";

const SECTIONS: { id: Section; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "customers", label: "Customer invoices" },
  { id: "suppliers", label: "Supplier invoices" },
  { id: "cash", label: "Cash flow" },
  { id: "review", label: "Review" },
  { id: "automations", label: "Automations" },
];

const isSection = (value: string | null): value is Section => SECTIONS.some((item) => item.id === value);

export function BillingScreen() {
  const { billing } = usePorts();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const viewParam = params.get("view");
  const section: Section = isSection(viewParam) ? viewParam : "overview";
  const filterParam = params.get("filter");

  const [version, setVersion] = useState(0);
  const [notice, setNotice] = useState("");
  const [customerId, setCustomerId] = useState<string | null>(null);
  const [supplierId, setSupplierId] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [adding, setAdding] = useState(false);
  const [cashDays, setCashDays] = useState(30);

  const dashboard = useResource(() => billing.dashboard(), `dash-${version}`);
  const sources = useResource(() => billing.sources(), `src-${version}`);
  const receivables = useResource(() => (section === "customers" ? billing.receivables() : Promise.resolve(null)), `rec-${section}-${version}`);
  const payables = useResource(() => (section === "suppliers" ? billing.payables() : Promise.resolve(null)), `pay-${section}-${version}`);
  const cash = useResource(() => (section === "cash" ? billing.cash(cashDays) : Promise.resolve(null)), `cash-${section}-${cashDays}-${version}`);
  const review = useResource(() => (section === "review" ? billing.review() : Promise.resolve(null)), `rev-${section}-${version}`);
  const automations = useResource(() => (section === "automations" ? billing.automations() : Promise.resolve(null)), `auto-${section}-${version}`);

  const go = useCallback(
    (next: Section, filter?: string) => {
      const query = new URLSearchParams();
      if (next !== "overview") query.set("view", next);
      if (filter) query.set("filter", filter);
      router.replace(`${pathname}${query.size ? `?${query}` : ""}`, { scroll: false });
    },
    [router, pathname],
  );

  const changed = useCallback((message: string) => {
    setNotice(message);
    setVersion((n) => n + 1);
  }, []);

  const open = (kind: "customer" | "supplier", id: string) => (kind === "customer" ? setCustomerId(id) : setSupplierId(id));
  const today = dashboard.data?.today ?? new Date().toISOString().slice(0, 10);
  const reviewCount = dashboard.data?.reviewCount ?? 0;

  return (
    <div>
      <PageHeader
        title="Invoices"
        hint="Money coming in, money going out, and what needs you today."
        actions={
          <div className="flex gap-2">
            <Button type="button" size="sm" onClick={() => setCreating(true)}>
              New invoice
            </Button>
            <Button type="button" size="sm" variant="outline" onClick={() => setAdding(true)}>
              Add supplier invoice
            </Button>
          </div>
        }
      />
      <Notice text={notice} onClose={() => setNotice("")} />
      <Tabs value={section} onValueChange={(value) => go(value as Section)} className="mb-4">
        <div className="-mx-1 overflow-x-auto px-1 pb-1">
        <TabsList className="w-max flex-nowrap">
          {SECTIONS.map((item) => (
            <TabsTrigger key={item.id} value={item.id} className="shrink-0 whitespace-nowrap">
              {item.label}
              {item.id === "review" && reviewCount > 0 ? <span className="ml-1.5 rounded-full bg-paper/20 px-1.5 text-[10px]">{reviewCount}</span> : null}
            </TabsTrigger>
          ))}
        </TabsList>
        </div>
      </Tabs>

      {section === "overview" ? (
        dashboard.status === "error" ? (
          <ErrorState what="Invoices" onRetry={dashboard.reload} />
        ) : dashboard.data ? (
          <div className="space-y-6">
            <SummaryCards cards={dashboard.data.cards} onOpen={(next, filter) => go(next, filter)} />
            <div>
              <h2 className="mb-2 text-sm font-medium">Do next</h2>
              <FocusList items={dashboard.data.focus} port={billing} onOpen={open} onDone={changed} />
            </div>
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h2 className="text-sm font-medium">Next two weeks</h2>
                <Button type="button" size="sm" variant="ghost" onClick={() => go("cash")}>
                  Open cash flow
                </Button>
              </div>
              <CashTimeline cash={dashboard.data.cash} compact onOpen={open} />
            </div>
          </div>
        ) : (
          <Skeleton className="h-96 rounded-3xl" />
        )
      ) : null}

      {section === "customers" ? (
        receivables.data ? (
          <ReceivablesTable
            rows={receivables.data}
            today={today}
            filter={(filterParam as ReceivableFilter) || "open"}
            onFilter={(filter) => go("customers", filter)}
            port={billing}
            onOpen={setCustomerId}
            onDone={changed}
            onNew={() => setCreating(true)}
          />
        ) : receivables.status === "error" ? (
          <ErrorState what="Customer invoices" onRetry={receivables.reload} />
        ) : (
          <Skeleton className="h-96 rounded-3xl" />
        )
      ) : null}

      {section === "suppliers" ? (
        payables.data ? (
          <PayablesTable
            rows={payables.data}
            today={today}
            filter={(filterParam as PayableFilter) || "open"}
            onFilter={(filter) => go("suppliers", filter)}
            port={billing}
            onOpen={setSupplierId}
            onDone={changed}
            onNew={() => setAdding(true)}
          />
        ) : payables.status === "error" ? (
          <ErrorState what="Supplier invoices" onRetry={payables.reload} />
        ) : (
          <Skeleton className="h-96 rounded-3xl" />
        )
      ) : null}

      {section === "cash" ? (
        <div>
          <div className="mb-3 flex items-center justify-between gap-3">
            <h2 className="text-sm font-medium">Cash flow from invoices</h2>
            <label className="text-xs text-muted">
              Look ahead{" "}
              <select className="rounded-xl border border-line bg-[var(--card)] px-2 py-1 text-sm" value={cashDays} onChange={(event) => setCashDays(Number(event.target.value))}>
                <option value={14}>14 days</option>
                <option value={30}>30 days</option>
                <option value={60}>60 days</option>
              </select>
            </label>
          </div>
          {cash.data ? <CashTimeline cash={cash.data} onOpen={open} /> : cash.status === "error" ? <ErrorState what="Cash flow" onRetry={cash.reload} /> : <Skeleton className="h-64 rounded-3xl" />}
        </div>
      ) : null}

      {section === "review" ? (
        review.data ? (
          <ReviewQueue items={review.data} port={billing} onOpen={open} onDone={changed} onList={(next) => go(next, "attention")} />
        ) : review.status === "error" ? (
          <ErrorState what="The review queue" onRetry={review.reload} />
        ) : (
          <Skeleton className="h-64 rounded-3xl" />
        )
      ) : null}

      {section === "automations" ? (
        automations.data && sources.data ? (
          <AutomationsPanel data={automations.data} sources={sources.data} port={billing} onData={() => setVersion((n) => n + 1)} onDone={setNotice} />
        ) : automations.status === "error" ? (
          <ErrorState what="Automations" onRetry={automations.reload} />
        ) : (
          <Skeleton className="h-64 rounded-3xl" />
        )
      ) : null}

      <InvoiceSheet id={customerId} port={billing} today={today} contacts={sources.data?.contacts ?? []} onClose={() => setCustomerId(null)} onChanged={changed} />
      <SupplierSheet id={supplierId} port={billing} today={today} onClose={() => setSupplierId(null)} onChanged={changed} />
      <NewInvoiceSheet
        open={creating}
        port={billing}
        sources={sources.data ?? null}
        onClose={() => setCreating(false)}
        onCreated={(message, id) => {
          setCreating(false);
          changed(message);
          setCustomerId(id);
        }}
      />
      <AddSupplierSheet
        open={adding}
        port={billing}
        onClose={() => setAdding(false)}
        onAdded={(message, id) => {
          setAdding(false);
          changed(message);
          setSupplierId(id);
        }}
      />
    </div>
  );
}
