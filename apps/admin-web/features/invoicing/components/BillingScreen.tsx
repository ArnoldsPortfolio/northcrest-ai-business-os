"use client";

import { PageHeader } from "@/components/page-header";
import { ErrorState } from "@/components/states";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { PlanBillingPanel } from "@/features/billing/PlanBillingPanel";
import { VendorsPanel } from "@/features/vendors/VendorsPanel";
import { usePorts } from "@/lib/ports";
import { useResource } from "@/lib/use-resource";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo, useState } from "react";
import { averageMonthlyRevenue, budgetStatus, burn, costRecords, discountOffers, marginByMonth, profitability } from "../finance";
import {
  DEFAULT_FORECAST,
  agingPayables,
  agingReceivables,
  buildClose,
  buildForecast,
  buildKpis,
  buildSummary,
  findAnomalies,
  slowPayers,
} from "../insights";
import { taxYear } from "../tax";
import type { BankKind, PayableFilter, ReceivableFilter, Section } from "../types";
import { AddExpenseSheet } from "./AddExpenseSheet";
import { AddSupplierSheet } from "./AddSupplierSheet";
import { AutomationsPanel } from "./AutomationsPanel";
import { type BankFilter, BankView } from "./BankView";
import { CashTimeline } from "./CashTimeline";
import { CloseView } from "./CloseView";
import { ControlsView } from "./ControlsView";
import { ExpenseSheet } from "./ExpenseSheet";
import { type ExpenseFilter, ExpensesView } from "./ExpensesView";
import { FocusList } from "./FocusList";
import { ForecastView } from "./ForecastView";
import { InsightsView } from "./InsightsView";
import { InvoiceSheet } from "./InvoiceSheet";
import { NewInvoiceSheet } from "./NewInvoiceSheet";
import { PayablesTable } from "./PayablesTable";
import { ProfitView } from "./ProfitView";
import { ReceivablesTable } from "./ReceivablesTable";
import { ReviewQueue } from "./ReviewQueue";
import { SummaryCards } from "./SummaryCards";
import { SupplierSheet } from "./SupplierSheet";
import { TaxView } from "./TaxView";
import { Notice } from "./bits";

const SECTIONS: { id: Section; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "customers", label: "Customer invoices" },
  { id: "suppliers", label: "Supplier invoices" },
  { id: "cash", label: "Cash flow" },
  { id: "insights", label: "Insights" },
  { id: "forecast", label: "Forecast" },
  { id: "expenses", label: "Expenses" },
  { id: "profit", label: "Profit" },
  { id: "bank", label: "Bank" },
  { id: "tax", label: "Tax prep" },
  { id: "close", label: "Month-end" },
  { id: "review", label: "Review" },
  { id: "automations", label: "Automations" },
  { id: "controls", label: "Controls" },
  { id: "vendors", label: "Vendors" },
];

// Five tabs a new user sees first. Everything else sits under "More".
const PRIMARY_SECTIONS: Section[] = ["overview", "customers", "suppliers", "cash", "review"];
const MORE_SECTIONS = SECTIONS.filter((item) => !PRIMARY_SECTIONS.includes(item.id));

const FINANCE_SECTIONS: Section[] = ["insights", "forecast", "close", "expenses", "profit", "bank", "tax"];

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
  const [cashOnHand, setCashOnHand] = useState("");
  const [expenseId, setExpenseId] = useState<string | null>(null);
  const [addingExpense, setAddingExpense] = useState(false);

  const dashboard = useResource(() => billing.dashboard(), `dash-${version}`);
  const sources = useResource(() => billing.sources(), `src-${version}`);
  const receivables = useResource(
    () => (section === "customers" ? billing.receivables() : Promise.resolve(null)),
    `rec-${section}-${version}`,
  );
  const payables = useResource(() => (section === "suppliers" ? billing.payables() : Promise.resolve(null)), `pay-${section}-${version}`);
  const cash = useResource(
    () => (section === "cash" ? billing.cash(cashDays) : Promise.resolve(null)),
    `cash-${section}-${cashDays}-${version}`,
  );
  const review = useResource(() => (section === "review" ? billing.review() : Promise.resolve(null)), `rev-${section}-${version}`);
  const automations = useResource(
    () => (section === "automations" || section === "controls" ? billing.automations() : Promise.resolve(null)),
    `auto-${section}-${version}`,
  );
  const audit = useResource(() => (section === "controls" ? billing.audit() : Promise.resolve(null)), `audit-${section}-${version}`);
  const finance = useResource(
    () =>
      FINANCE_SECTIONS.includes(section)
        ? Promise.all([
            billing.receivables(),
            billing.payables(),
            billing.review(),
            billing.expenses(),
            billing.budgets(),
            billing.compliance(),
            billing.bank(),
          ])
        : Promise.resolve(null),
    `fin-${section}-${version}`,
  );
  const insights = useMemo(() => {
    if (!finance.data) return null;
    const [rec, pay, rev, expenseBoard, budgetList, complianceList, bankBoard] = finance.data;
    const now = dashboard.data?.today ?? new Date().toISOString().slice(0, 10);
    const forecast = buildForecast(rec, pay, now, DEFAULT_FORECAST);
    const { costs } = costRecords(expenseBoard.items, pay);
    const cashValue = cashOnHand.trim() === "" || Number.isNaN(Number(cashOnHand)) ? null : Number(cashOnHand);
    return {
      rec,
      pay,
      now,
      expenseBoard,
      budgetList,
      complianceList,
      bankBoard,
      costs,
      averageRevenue: averageMonthlyRevenue(rec, now),
      budgetView: budgetStatus(budgetList, costs, now),
      margins: marginByMonth(rec, costs, now),
      burn: burn(rec, costs, now, cashValue),
      profit: profitability(rec, costs),
      taxYears: [String(Number(now.slice(0, 4))), String(Number(now.slice(0, 4)) - 1)].map((year) => taxYear(year, rec, costs)),
      close: buildClose(rec, pay, rev, now, { expenses: expenseBoard.items, compliance: complianceList, bank: bankBoard.items }),
      data: {
        summary: buildSummary(rec, pay, rev, forecast, now),
        ...buildKpis(rec, pay, now),
        receivableAging: agingReceivables(rec),
        payableAging: agingPayables(pay),
        slow: slowPayers(rec),
        anomalies: findAnomalies(rec, pay),
        discounts: discountOffers(pay, now),
      },
    };
  }, [finance.data, dashboard.data?.today, cashOnHand]);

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
  const openRecord = (kind: BankKind, id: string) =>
    kind === "invoice" ? setCustomerId(id) : kind === "bill" ? setSupplierId(id) : setExpenseId(id);
  const today = dashboard.data?.today ?? new Date().toISOString().slice(0, 10);
  const reviewCount = dashboard.data?.reviewCount ?? 0;

  return (
    <div>
      <PageHeader
        title="Finance"
        hint="Invoices, vendors, money coming in, money going out, and what needs you today."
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
        <div className="-mx-1 flex items-center overflow-x-auto px-1 pb-1">
          <TabsList className="w-max flex-nowrap">
            {SECTIONS.filter((item) => PRIMARY_SECTIONS.includes(item.id)).map((item) => (
              <TabsTrigger key={item.id} value={item.id} className="shrink-0 whitespace-nowrap">
                {item.label}
                {item.id === "review" && reviewCount > 0 ? (
                  <span className="ml-1.5 rounded-full bg-paper/20 px-1.5 text-[10px]">{reviewCount}</span>
                ) : null}
              </TabsTrigger>
            ))}
          </TabsList>
          <label className="relative ml-2 inline-flex shrink-0 items-center">
            <span className="sr-only">More finance pages</span>
            <select
              value={MORE_SECTIONS.some((item) => item.id === section) ? section : ""}
              onChange={(event) => event.target.value && go(event.target.value as Section)}
              className={`h-9 rounded-xl border px-3 text-sm ${MORE_SECTIONS.some((item) => item.id === section) ? "border-accent" : "border-line"} bg-transparent`}
            >
              <option value="">More</option>
              {MORE_SECTIONS.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      </Tabs>

      {section === "overview" ? (
        dashboard.status === "error" ? (
          <ErrorState what="Invoices" onRetry={dashboard.reload} />
        ) : dashboard.data ? (
          <div className="space-y-6">
            <PlanBillingPanel compact />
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
              <select
                className="rounded-xl border border-line glass-card px-2 py-1 text-sm"
                value={cashDays}
                onChange={(event) => setCashDays(Number(event.target.value))}
              >
                <option value={14}>14 days</option>
                <option value={30}>30 days</option>
                <option value={60}>60 days</option>
              </select>
            </label>
          </div>
          {cash.data ? (
            <CashTimeline cash={cash.data} onOpen={open} />
          ) : cash.status === "error" ? (
            <ErrorState what="Cash flow" onRetry={cash.reload} />
          ) : (
            <Skeleton className="h-64 rounded-3xl" />
          )}
        </div>
      ) : null}

      {FINANCE_SECTIONS.includes(section) ? (
        insights ? (
          section === "insights" ? (
            <InsightsView
              data={insights.data}
              onOpen={open}
              onGo={(target) => go(target.section, target.filter)}
              onOpenBill={setSupplierId}
            />
          ) : section === "forecast" ? (
            <ForecastView
              receivables={insights.rec}
              payables={insights.pay}
              today={insights.now}
              cash={cashOnHand}
              onCash={setCashOnHand}
              averageRevenue={insights.averageRevenue}
              onOpen={open}
            />
          ) : section === "expenses" ? (
            <ExpensesView
              board={insights.expenseBoard}
              budgets={insights.budgetList}
              view={insights.budgetView}
              filter={(filterParam as ExpenseFilter) || "submitted"}
              onFilter={(next) => go("expenses", next)}
              port={billing}
              onOpen={setExpenseId}
              onOpenBill={setSupplierId}
              onAdd={() => setAddingExpense(true)}
              onDone={changed}
            />
          ) : section === "bank" ? (
            <BankView
              board={insights.bankBoard}
              filter={(filterParam as BankFilter) || "unmatched"}
              onFilter={(next) => go("bank", next)}
              port={billing}
              onOpen={openRecord}
              onDone={changed}
            />
          ) : section === "tax" ? (
            <TaxView
              years={insights.taxYears}
              dates={insights.complianceList.filter((item) => item.kind === "tax")}
              onOpen={open}
              onExpense={setExpenseId}
              onBill={setSupplierId}
              onGoClose={() => go("close")}
            />
          ) : section === "profit" ? (
            <ProfitView
              margins={insights.margins}
              burn={insights.burn}
              profit={insights.profit}
              cash={cashOnHand}
              onCash={setCashOnHand}
              onOpen={open}
              onExpense={setExpenseId}
              onBill={setSupplierId}
            />
          ) : (
            <CloseView
              close={insights.close}
              onGo={(target) => go(target.section, target.filter)}
              compliance={insights.complianceList}
              today={insights.now}
              onAdd={async (input) => changed((await billing.addCompliance(input)).message)}
              onToggle={async (id, done) => changed((await billing.completeCompliance(id, done)).message)}
            />
          )
        ) : finance.status === "error" ? (
          <ErrorState what="Insights" onRetry={finance.reload} />
        ) : (
          <Skeleton className="h-96 rounded-3xl" />
        )
      ) : null}

      {section === "vendors" ? <VendorsPanel /> : null}
      {section === "controls" ? (
        automations.data && audit.data ? (
          <ControlsView automations={automations.data} audit={audit.data} onOpen={open} onOpenExpense={setExpenseId} />
        ) : automations.status === "error" || audit.status === "error" ? (
          <ErrorState what="Controls" onRetry={() => setVersion((n) => n + 1)} />
        ) : (
          <Skeleton className="h-96 rounded-3xl" />
        )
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
          <AutomationsPanel
            data={automations.data}
            sources={sources.data}
            port={billing}
            onData={() => setVersion((n) => n + 1)}
            onDone={setNotice}
          />
        ) : automations.status === "error" ? (
          <ErrorState what="Automations" onRetry={automations.reload} />
        ) : (
          <Skeleton className="h-64 rounded-3xl" />
        )
      ) : null}

      <InvoiceSheet
        id={customerId}
        port={billing}
        today={today}
        contacts={sources.data?.contacts ?? []}
        onClose={() => setCustomerId(null)}
        onChanged={changed}
      />
      <ExpenseSheet id={expenseId} port={billing} jobs={finance.data?.[0] ?? []} onClose={() => setExpenseId(null)} onChanged={changed} />
      <AddExpenseSheet
        open={addingExpense}
        port={billing}
        jobs={finance.data?.[0] ?? []}
        onClose={() => setAddingExpense(false)}
        onAdded={(message, id) => {
          setAddingExpense(false);
          changed(message);
          setExpenseId(id);
        }}
      />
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
