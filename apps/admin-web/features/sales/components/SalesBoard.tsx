"use client";

import { PageHeader } from "@/components/page-header";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { STAGES, hours, money, percent, sourceLabel, stageLabel } from "../labels";
import { ImportSheet } from "./ImportSheet";
import { SpendForm } from "./SpendForm";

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
      <SpendForm />
      <ImportSheet />
      {notice ? <p className="text-sm">{notice}</p> : null}
      <ul className="space-y-3">
        {board.leads.map((lead) => (
          <LeadCard key={lead.id} lead={lead} staff={board.staff} focused={lead.id === focusLead} onMove={move} onAssign={assign} />
        ))}
        {board.leads.length === 0 ? <li className="text-sm">No leads yet.</li> : null}
      </ul>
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
}: {
  lead: Lead;
  staff: Staff[];
  focused: boolean;
  onMove: (lead: Lead, stage: string, lostReason: string) => void;
  onAssign: (lead: Lead, userId: string) => void;
}) {
  const [reason, setReason] = useState(lead.lost_reason);
  const quoteNote = lead.quote_from === "contact" ? "From this customer, not this lead yet" : "On this lead";
  return (
    <li id={`lead-${lead.id}`} className={cn("rounded-3xl border border-line glass-card p-4", focused ? "is-focused" : "")}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-medium">{lead.name}</p>
          <p className="text-sm">
            {sourceLabel(lead.source)}
            {lead.campaign ? ` · ${lead.campaign}` : ""} · {lead.phone || lead.email || "No phone or email"}
          </p>
        </div>
        <p className="text-sm">{stageLabel(lead.stage)}</p>
      </div>
      <p className="mt-2 text-sm">
        Quote {money(lead.quote_total)} <span className="text-muted">({quoteNote})</span>
        {" · "}Invoice {money(lead.invoice_total)}
        {lead.balance_amount ? ` · Still open ${money(lead.balance_amount)}` : ""}
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        {STAGES.map((stage) => (
          <button
            key={stage}
            type="button"
            className="min-h-10 rounded-full border border-line px-3 py-1 text-sm"
            onClick={() => onMove(lead, stage, reason)}
          >
            {stageLabel(stage)}
          </button>
        ))}
      </div>
      <label className="mt-3 block text-sm">
        Why we lost it
        <input
          className="mt-1 w-full rounded-xl border border-line px-3 py-2"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
      </label>
      <label className="mt-3 block text-sm">
        Who owns it
        <select
          className="mt-1 w-full rounded-xl border border-line bg-transparent px-3 py-2"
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
    </li>
  );
}

function plain(message: string): string {
  if (message.includes("lost")) return "Add a short reason this lead was lost.";
  return "Could not update this lead.";
}
