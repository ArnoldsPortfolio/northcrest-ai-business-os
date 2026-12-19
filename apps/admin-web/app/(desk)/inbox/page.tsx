"use client";

import { api } from "@/lib/api";
import { useEffect, useState } from "react";

type Lead = { id: string; full_name: string; problem: string; status: string; tier: string | null };

export default function InboxPage() {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [name, setName] = useState("Drew Patel");
  const [phone, setPhone] = useState("7025550177");
  const [problem, setProblem] = useState("Thermostat blank");
  const [note, setNote] = useState("");

  function load() {
    api<{ leads: Lead[] }>("/v1/dashboard").then((data) => setLeads(data.leads));
  }

  useEffect(() => {
    api<{ leads: Lead[] }>("/v1/dashboard").then((data) => setLeads(data.leads));
  }, []);

  async function simulate(event: React.FormEvent) {
    event.preventDefault();
    const result = await api<{ tier: string; score: number }>("/v1/simulator/leads", {
      method: "POST",
      body: JSON.stringify({ name, phone, problem, postal_code: "89117", budget_amount: "220.00" }),
    });
    setNote(`Lead stored. Score tier ${result.tier} (${result.score}). The mock SMS was recorded. No vendor was billed.`);
    load();
  }

  return (
    <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-[20rem_minmax(0,1fr)]">
      <form onSubmit={simulate} className="space-y-3 rounded-3xl border border-line bg-[var(--card)] p-4">
        <h1 className="display text-3xl leading-tight">Inbox</h1>
        <p className="text-sm opacity-70">Simulate an inbound text. The telephony adapter is a mock.</p>
        <label className="block text-sm">
          Name
          <input
            className="mt-1 min-h-11 w-full rounded-xl border border-line px-3 py-2"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        <label className="block text-sm">
          Phone
          <input
            className="mt-1 min-h-11 w-full rounded-xl border border-line px-3 py-2"
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
          />
        </label>
        <label className="block text-sm">
          Problem
          <input
            className="mt-1 min-h-11 w-full rounded-xl border border-line px-3 py-2"
            value={problem}
            onChange={(event) => setProblem(event.target.value)}
          />
        </label>
        <button type="submit" className="rounded-full bg-accent px-4 py-2 text-white">
          Simulate text lead
        </button>
        {note ? <p className="text-sm">{note}</p> : null}
      </form>
      <ul className="space-y-3">
        {leads.map((lead) => (
          <li key={lead.id} className="rounded-3xl border border-line bg-[var(--card)] p-4">
            <p className="font-medium">{lead.full_name}</p>
            <p className="text-sm">{lead.problem}</p>
            <p className="text-xs opacity-60">
              {lead.status} {lead.tier ? `· tier ${lead.tier}` : ""}
            </p>
          </li>
        ))}
        {leads.length === 0 ? <li className="text-sm opacity-60">No leads yet.</li> : null}
      </ul>
    </div>
  );
}
