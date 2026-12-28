"use client";

import { PageHeader } from "@/components/page-header";
import { serverDetail } from "@/features/mail/mail";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { type StageFilter, filterLeads, stageCounts } from "../filter";
import { STAGES, STAGE_LABELS, hours, money, percent, sourceLabel, stageLabel } from "../labels";
import { AddLeadForm } from "./AddLeadForm";
import { ImportSheet } from "./ImportSheet";
import { SpendForm } from "./SpendForm";
import { VisitFields, useTechnicians } from "./VisitFields";

type Lead = {
  id: string;
  name: string;
  phone: string;
  email: string;
  source: string;
  campaign: string;
  stage: string;
  lost_reason: string;
  owner_id: string;
  owner_name: string;
  quote_total: string | null;
  quote_from: string;
  invoice_total: string | null;
  balance_amount: string | null;
};

type Staff = { id: string; full_name: string; role: string };

type Board = {
  leads: Lead[];
  staff: Staff[];
  kpis: {
    lead_count: number;
    by_source: { source: string; count: number }[];
    collected: string;
    pipeline: string;
    contact_rate: number | null;
    quote_rate: number | null;
    close_rate: number | null;
    average_deal: string | null;
    speed_to_lead_hours: number | null;
    outstanding: string;
  };
};

export function SalesBoard() {
  const params = useSearchParams();
  const focusLead = params.get("lead");
  const [board, setBoard] = useState<Board | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [stage, setStage] = useState<StageFilter>("all");
  const [query, setQuery] = useState("");
  const [adding, setAdding] = useState(false);

  function load() {
    api<Board>("/v1/sales")
      .then((data) => {
        setBoard(data);
        setError("");
      })
      .catch((reason: Error) =>
        setError(reason.message.includes("owner") ? "Sales is for the owner and the dispatcher." : "Could not load sales."),
      );
  }

  useEffect(() => {
    load();
  }, []);

  async function move(lead: Lead, stage: string, lostReason: string) {
    setNotice("");
    try {
      await api(`/v1/sales/leads/${lead.id}/stage`, {
        method: "POST",
        body: JSON.stringify({ stage, lost_reason: lostReason }),
      });
      load();
    } catch (reason) {
      setNotice(reason instanceof Error ? plain(reason.message) : "Could not update this lead.");
    }
  }

  async function assign(lead: Lead, userId: string) {
    if (!userId) return;
    await api(`/v1/sales/leads/${lead.id}/owner`, { method: "POST", body: JSON.stringify({ user_id: userId }) });
    load();
  }

  useEffect(() => {
    if (!focusLead || !board) return;
    document.getElementById(`lead-${focusLead}`)?.scrollIntoView({ block: "center" });
  }, [board, focusLead]);

  if (error) return <p className="text-sm">{error}</p>;
  if (!board) return <p className="text-sm">Loading sales…</p>;
  const shown = filterLeads(board.leads, stage, query);
  const sources = board.kpis.by_source.map((row) => `${sourceLabel(row.source)} ${row.count}`).join(" · ");
  return (
    <div className="space-y-4">
      <PageHeader title="Sales" hint="Every lead, who is working it, and where the money stands." />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Leads, last 30 days" value={String(board.kpis.lead_count)} detail={sources || "No leads yet"} />
        <Stat label="Money collected" value={money(board.kpis.collected)} detail="Paid invoices" />
        <Stat label="Quotes still open" value={money(board.kpis.pipeline)} detail="Not accepted yet" />
        <Stat label="Close rate" value={percent(board.kpis.close_rate)} detail={`Quote rate ${percent(board.kpis.quote_rate)}`} />
        <Stat label="How fast we reply" value={hours(board.kpis.speed_to_lead_hours)} detail="Time until someone is marked talked to" />
        <Stat label="Still owed" value={money(board.kpis.outstanding)} detail="Invoice balances" />
      </div>
      {notice ? <output className="block text-sm">{notice}</output> : null}
      {adding ? (
        <AddLeadForm
          onCancel={() => setAdding(false)}
          onDone={(message) => {
            setAdding(false);
            setNotice(message);
            load();
          }}
        />
      ) : (
        <div>
          <button
            type="button"
            className="min-h-11 rounded-full bg-accent-strong px-5 text-sm font-medium text-white"
            onClick={() => setAdding(true)}
          >
            Add a lead
          </button>
        </div>
      )}
      <LeadFilters leads={board.leads} stage={stage} query={query} onStage={setStage} onQuery={setQuery} />
      <ul className="space-y-2">
        {shown.map((lead) => (
          <LeadCard
            key={lead.id}
            lead={lead}
            staff={board.staff}
            focused={lead.id === focusLead}
            onMove={move}
            onAssign={assign}
            onNotice={(message) => setNotice(message)}
          />
        ))}
        {board.leads.length === 0 ? (
          <li className="text-sm">No leads yet. They show up here when a form, a call or a text comes in.</li>
        ) : null}
        {board.leads.length > 0 && shown.length === 0 ? (
          <li className="text-sm text-muted">No leads match. Try another stage or fewer words.</li>
        ) : null}
      </ul>
      <details className="rounded-3xl border border-line glass-card p-4">
        <summary className="min-h-10 cursor-pointer text-sm font-medium">Ad spend and spreadsheet import</summary>
        <div className="mt-3 space-y-4">
          <SpendForm />
          <ImportSheet />
        </div>
      </details>
    </div>
  );
}

function LeadFilters({
  leads,
  stage,
  query,
  onStage,
  onQuery,
}: {
  leads: Lead[];
  stage: StageFilter;
  query: string;
  onStage: (stage: StageFilter) => void;
  onQuery: (query: string) => void;
}) {
  const counts = stageCounts(leads);
  const options: StageFilter[] = ["all", ...STAGES];
  return (
    <div className="space-y-2">
      <label className="block">
        <span className="sr-only">Search leads</span>
        <input
          type="search"
          value={query}
          onChange={(event) => onQuery(event.target.value)}
          placeholder="Search by name, phone or email"
          className="min-h-11 w-full rounded-2xl border border-line bg-transparent px-4 text-sm"
        />
      </label>
      <div className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1" role="group" aria-label="Lead stage">
        {options.map((option) => (
          <button
            key={option}
            type="button"
            aria-pressed={stage === option}
            onClick={() => onStage(option)}
            className={cn(
              "min-h-10 shrink-0 whitespace-nowrap rounded-full border px-3 text-sm",
              stage === option ? "border-accent bg-accent-strong text-white" : "border-line text-muted",
            )}
          >
            {option === "all" ? "All" : STAGE_LABELS[option]} {counts[option]}
          </button>
        ))}
      </div>
    </div>
  );
}

function Stat({ label, value, detail }: { label: string; value: string; detail: string }) {
  return (
    <section className="rounded-3xl border border-line glass-card p-4">
      <p className="text-xs uppercase tracking-wide">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
      <p className="text-sm">{detail}</p>
    </section>
  );
}

function LeadCard({
  lead,
  staff,
  focused,
  onMove,
  onAssign,
  onNotice,
}: {
  lead: Lead;
  staff: Staff[];
  focused: boolean;
  onMove: (lead: Lead, stage: string, lostReason: string) => void;
  onAssign: (lead: Lead, userId: string) => void;
  onNotice: (message: string) => void;
}) {
  const [open, setOpen] = useState(focused);
  const [askingWhy, setAskingWhy] = useState(false);
  const [reason, setReason] = useState(lead.lost_reason);
  const quoteNote = lead.quote_from === "contact" ? "From this customer, not this lead yet" : "On this lead";
  const moneyLine = lead.invoice_total
    ? `Invoice ${money(lead.invoice_total)}`
    : lead.quote_total
      ? `Quote ${money(lead.quote_total)}`
      : "";
  const current = (STAGES as readonly string[]).includes(lead.stage) ? lead.stage : "new";
  return (
    <li id={`lead-${lead.id}`} className={cn("rounded-3xl border border-line glass-card", focused ? "is-focused" : "")}>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex min-h-14 w-full items-center justify-between gap-3 p-4 text-left"
      >
        <span className="min-w-0">
          <span className="block truncate font-medium">{lead.name}</span>
          <span className="block truncate text-sm text-muted">
            {sourceLabel(lead.source)}
            {lead.campaign ? ` · ${lead.campaign}` : ""} · {lead.phone || lead.email || "No phone or email"}
          </span>
        </span>
        <span className="shrink-0 text-right">
          <span className="block rounded-full border border-line px-2.5 py-0.5 text-xs">{stageLabel(lead.stage)}</span>
          {moneyLine ? <span className="mt-1 block text-xs text-muted">{moneyLine}</span> : null}
        </span>
      </button>
      {open ? (
        <div className="space-y-3 border-t border-line p-4">
          <p className="text-sm">
            Quote {money(lead.quote_total)} <span className="text-muted">({quoteNote})</span>
            {" · "}Invoice {money(lead.invoice_total)}
            {lead.balance_amount ? ` · Still open ${money(lead.balance_amount)}` : ""}
          </p>
          <div className="flex flex-wrap gap-2" role="group" aria-label={`Move ${lead.name} to`}>
            {STAGES.map((stage) => (
              <button
                key={stage}
                type="button"
                aria-pressed={current === stage}
                className={cn(
                  "min-h-10 rounded-full border px-3 py-1 text-sm",
                  current === stage ? "border-accent bg-accent-strong text-white" : "border-line",
                )}
                onClick={() => {
                  if (stage === "lost") {
                    setAskingWhy(true);
                    return;
                  }
                  setAskingWhy(false);
                  onMove(lead, stage, "");
                }}
              >
                {stageLabel(stage)}
              </button>
            ))}
          </div>
          {askingWhy || (current === "lost" && lead.lost_reason) ? (
            <div className="space-y-2">
              <label className="block text-sm">
                Why we lost it
                <input
                  className="mt-1 min-h-11 w-full rounded-xl border border-line bg-transparent px-3 py-2"
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                />
              </label>
              {askingWhy ? (
                <button
                  type="button"
                  className="min-h-10 rounded-full bg-accent-strong px-4 text-sm text-white"
                  onClick={() => {
                    onMove(lead, "lost", reason);
                    setAskingWhy(false);
                  }}
                >
                  Mark lost
                </button>
              ) : null}
            </div>
          ) : null}
          <BookVisit lead={lead} open={open} onNotice={onNotice} />
          <label className="block text-sm">
            Who owns it
            <select
              className="mt-1 min-h-11 w-full rounded-xl border border-line bg-transparent px-3 py-2"
              value={lead.owner_id}
              onChange={(event) => onAssign(lead, event.target.value)}
            >
              <option value="">{lead.owner_name || "No one yet"}</option>
              {staff.map((person) => (
                <option key={person.id} value={person.id}>
                  {person.full_name}
                </option>
              ))}
            </select>
          </label>
        </div>
      ) : null}
    </li>
  );
}

function BookVisit({ lead, open, onNotice }: { lead: Lead; open: boolean; onNotice: (message: string) => void }) {
  const [showing, setShowing] = useState(false);
  const [when, setWhen] = useState("");
  const [who, setWho] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const people = useTechnicians(open && showing);

  async function book() {
    setBusy(true);
    setError("");
    try {
      await api(`/v1/leads/${lead.id}/visit`, { method: "POST", body: JSON.stringify({ starts_at: when, technician_id: who }) });
      setShowing(false);
      setWhen("");
      onNotice(`Visit booked for ${lead.name}. A confirmation text goes out if they agreed to texts and texting is turned on.`);
    } catch (caught) {
      setError((caught instanceof Error ? serverDetail(caught) : "") || "The visit could not be booked.");
    } finally {
      setBusy(false);
    }
  }

  if (!showing) {
    return (
      <button type="button" className="min-h-10 rounded-full border border-line px-4 text-sm" onClick={() => setShowing(true)}>
        Book a visit
      </button>
    );
  }
  return (
    <div className="space-y-2 rounded-2xl border border-line p-3">
      <VisitFields people={people} when={when} who={who} onWhen={setWhen} onWho={setWho} />
      {error ? (
        <p role="alert" className="text-sm">
          {error}
        </p>
      ) : null}
      <div className="flex gap-2">
        <button
          type="button"
          disabled={busy || !when || !who}
          className="min-h-10 rounded-full bg-accent-strong px-4 text-sm text-white disabled:opacity-50"
          onClick={book}
        >
          {busy ? "Booking…" : "Book visit"}
        </button>
        <button type="button" className="min-h-10 rounded-full border border-line px-4 text-sm" onClick={() => setShowing(false)}>
          Cancel
        </button>
      </div>
    </div>
  );
}

function plain(message: string): string {
  if (message.includes("lost")) return "Add a short reason this lead was lost.";
  return "Could not update this lead.";
}
