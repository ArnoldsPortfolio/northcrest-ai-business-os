"use client";

import { UsagePanel } from "@/features/insights/UsagePanel";
import type { Details, Overview } from "@/features/insights/types";
import { agingRows, categoryLabel, money } from "@/features/insights/view";
import { api } from "@/lib/api";
import { Lightbulb } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

const card = "glass-tile rounded-2xl p-4";

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="space-y-2">
      <h2 className="text-sm font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function Empty({ text }: { text: string }) {
  return <p className="rounded-2xl border border-dashed border-line px-4 py-4 text-center text-sm text-muted">{text}</p>;
}

export default function InsightsPage() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [details, setDetails] = useState<Details | null>(null);
  const [failed, setFailed] = useState(false);
  const [emailOn, setEmailOn] = useState(false);

  function load() {
    Promise.all([api<Overview>("/v1/insights/overview"), api<Details>("/v1/insights/details")])
      .then(([a, b]) => {
        setOverview(a);
        setDetails(b);
      })
      .catch(() => setFailed(true));
  }

  useEffect(load, []);

  async function match(paymentId: string, invoiceId: string) {
    await api("/v1/insights/reconcile", { method: "POST", body: JSON.stringify({ payment_id: paymentId, invoice_id: invoiceId }) }).catch(
      () => undefined,
    );
    load();
  }

  useEffect(() => {
    api<{ enabled: boolean }>("/v1/insights/briefing-email")
      .then((data) => setEmailOn(data.enabled))
      .catch(() => undefined);
  }, []);

  async function toggleEmail(next: boolean) {
    setEmailOn(next);
    await api("/v1/insights/briefing-email", { method: "PUT", body: JSON.stringify({ enabled: next }) }).catch(() => setEmailOn(!next));
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <header>
        <h1 className="display flex items-center gap-2 text-3xl leading-tight">
          <Lightbulb size={26} aria-hidden /> Insights
        </h1>
        <p className="mt-1 text-sm text-muted">Your day, your money, your customers. Drafts here are never sent for you.</p>
      </header>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={emailOn} onChange={(event) => toggleEmail(event.target.checked)} />
        Email me the briefing each morning and evening
        <span className="text-xs text-muted">(needs email set up on the server)</span>
      </label>
      {failed ? <p className="text-sm text-red-700">Could not load this right now. Owners only.</p> : null}
      {overview ? (
        <div className={card}>
          <p className="text-xs uppercase tracking-wide text-muted">
            {overview.briefing.kind === "morning" ? "Morning briefing" : "End of day"}
          </p>
          <p className="mt-1 text-sm text-ink">{overview.briefing.text}</p>
          <p className="mt-3 text-xs text-muted">
            Owed {money(overview.owed)} · Paid in 30 days {money(overview.paid_30d)} · {overview.open_leads} open leads · {overview.unread}{" "}
            messages
          </p>
        </div>
      ) : null}
      {details ? (
        <>
          <Section title="Worth your attention">
            {details.recommendations.length === 0 ? (
              <Empty text="Nothing needs you right now." />
            ) : (
              <ul className="space-y-2">
                {details.recommendations.map((item) => (
                  <li key={item.key} className={card}>
                    <Link href={item.href} className="text-sm font-medium text-ink underline-offset-2 hover:underline">
                      {item.title}
                    </Link>
                    <p className="text-xs text-muted">{item.why}</p>
                  </li>
                ))}
              </ul>
            )}
          </Section>
          <Section title="Messages, sorted by what needs you first">
            {details.inbox.length === 0 ? (
              <Empty text="No customer messages yet." />
            ) : (
              <ul className="space-y-2">
                {details.inbox.slice(0, 8).map((row) => (
                  <li key={row.id} className={card}>
                    <p className="text-sm text-ink">
                      <span className="font-medium">{row.contact_name}</span>{" "}
                      <span className="text-xs text-muted">· {categoryLabel(row.category)}</span>
                    </p>
                    <p className="text-sm text-muted">{row.summary}</p>
                    <details className="mt-2 text-xs">
                      <summary className="cursor-pointer text-ink">Draft reply (not sent)</summary>
                      <p className="mt-1 whitespace-pre-wrap text-muted">{row.draft_reply}</p>
                    </details>
                  </li>
                ))}
              </ul>
            )}
          </Section>
          <Section title="Money">
            <div className={card}>
              <ul className="grid gap-1 text-sm sm:grid-cols-2">
                {agingRows(details.finance.aging).map((row) => (
                  <li key={row.label} className="flex justify-between gap-4">
                    <span className="text-muted">{row.label}</span>
                    <span className="text-ink">{money(row.amount)}</span>
                  </li>
                ))}
              </ul>
            </div>
            {details.finance.cash_flow ? (
              <div className={`${card} text-sm`}>
                Next 30 days, a rough estimate: {money(details.finance.cash_flow.expected_in)} due in,{" "}
                {money(details.finance.cash_flow.expected_out)} going out to vendors, net {money(details.finance.cash_flow.net)}.{" "}
                {money(details.finance.cash_flow.of_which_overdue)} of the money due in is already late.
              </div>
            ) : null}
            {(details.finance.unmatched ?? []).map((row) => (
              <div key={row.payment_id} className={card}>
                <p className="text-sm text-ink">A {money(row.amount)} payment is not matched to an invoice.</p>
                {row.confidence === "exact" ? (
                  <button
                    type="button"
                    onClick={() => match(row.payment_id, row.matches[0].invoice_id)}
                    className="mt-2 h-8 rounded-full bg-accent-strong px-3 text-xs text-white"
                  >
                    Match to {row.matches[0].contact_name}
                  </button>
                ) : (
                  <p className="text-xs text-muted">
                    {row.confidence === "ambiguous"
                      ? "More than one invoice has this amount. Match it by hand."
                      : "No invoice has this amount."}
                  </p>
                )}
              </div>
            ))}
            {details.finance.overdue.map((row) => (
              <div key={row.id} className={card}>
                <p className="text-sm text-ink">
                  {row.contact_name} · {money(row.balance)} · {row.days_late} days late
                </p>
                <details className="mt-1 text-xs">
                  <summary className="cursor-pointer text-ink">Follow-up draft (not sent)</summary>
                  <p className="mt-1 text-muted">{row.follow_up}</p>
                </details>
              </div>
            ))}
          </Section>
          <Section title="Sales">
            {details.sales.quiet.length === 0 ? (
              <Empty text="No leads have gone quiet." />
            ) : (
              <ul className="space-y-2">
                {details.sales.quiet.slice(0, 6).map((lead) => (
                  <li key={lead.id} className={`${card} text-sm`}>
                    {lead.contact_name} · {lead.problem || "No details"} · quiet for {lead.idle_days} days
                  </li>
                ))}
              </ul>
            )}
          </Section>
          <Section title="Reviews">
            {details.reputation.needs_reply.map((row) => (
              <div key={row.id} className={card}>
                <p className="text-sm text-ink">
                  {row.contact_name} gave {row.rating} out of 5
                </p>
                {row.draft_reply ? (
                  <details className="mt-1 text-xs">
                    <summary className="cursor-pointer text-ink">Reply draft (not sent)</summary>
                    <p className="mt-1 text-muted">{row.draft_reply}</p>
                  </details>
                ) : null}
              </div>
            ))}
            {(details.reputation.requests ?? []).slice(0, 3).map((ask) => (
              <details key={ask.contact_id} className={`${card} text-xs`}>
                <summary className="cursor-pointer text-sm text-ink">Ask {ask.contact_name} for a rating (draft)</summary>
                <p className="mt-1 text-muted">{ask.draft}</p>
              </details>
            ))}
            <div className={`${card} text-sm`}>
              {details.reputation.count === 0
                ? "No reviews yet."
                : `${details.reputation.count} reviews, average ${details.reputation.average ?? "n/a"} out of 5. ${details.reputation.needs_reply.length} low rating(s) to answer.`}
            </div>
          </Section>
        </>
      ) : null}
      <UsagePanel />
    </div>
  );
}
