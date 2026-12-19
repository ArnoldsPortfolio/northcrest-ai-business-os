"use client";

import { type FormEvent, useEffect, useState } from "react";
import { sourceLabel } from "../labels";

type Ratio = {
  channel: string;
  campaign: string;
  spend: string;
  leads: number;
  cost_per_lead: string | null;
  cac: string | null;
  roas: string | null;
};

type SpendList = { entries: { id: string; channel: string; campaign: string; amount: string; spent_on: string }[]; ratios: Ratio[] };

export function SpendForm() {
  const [list, setList] = useState<SpendList | null>(null);
  const [channel, setChannel] = useState("web");
  const [campaign, setCampaign] = useState("");
  const [amount, setAmount] = useState("");
  const [spentOn, setSpentOn] = useState("2026-12-01");
  const [notice, setNotice] = useState("");

  function load() {
    fetch("/api/backend/v1/spend")
      .then((response) => response.json())
      .then((data: SpendList) => setList(data))
      .catch(() => setNotice("Could not load ad spend."));
  }

  useEffect(() => {
    load();
  }, []);

  async function save(event: FormEvent) {
    event.preventDefault();
    const response = await fetch("/api/backend/v1/spend", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ channel, campaign, spent_on: spentOn, amount }),
    });
    const payload = (await response.json()) as { detail?: string };
    if (!response.ok) {
      setNotice(typeof payload.detail === "string" ? payload.detail : "Could not save that spend.");
      return;
    }
    setAmount("");
    setNotice("Saved. This does not launch an ad.");
    load();
  }

  return (
    <section className="rounded-3xl border border-line bg-[var(--card)] p-4">
      <h2 className="text-lg font-semibold">Ad spend</h2>
      <p className="mt-1 text-sm opacity-70">Type what you spent. The cost per lead uses the same source name as the lead.</p>
      <form onSubmit={save} className="mt-3 grid gap-2 sm:grid-cols-4">
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm"
          value={channel}
          onChange={(event) => setChannel(event.target.value)}
          aria-label="Source"
        />
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm"
          value={campaign}
          onChange={(event) => setCampaign(event.target.value)}
          placeholder="Campaign"
          aria-label="Campaign"
        />
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm"
          type="date"
          value={spentOn}
          onChange={(event) => setSpentOn(event.target.value)}
          aria-label="Date"
        />
        <input
          className="rounded-xl border border-line px-3 py-2 text-sm"
          value={amount}
          onChange={(event) => setAmount(event.target.value)}
          placeholder="Amount"
          aria-label="Amount"
        />
        <button type="submit" className="rounded-full border border-line px-3 py-1 text-sm sm:col-span-4 sm:w-fit">
          Save spend
        </button>
      </form>
      {notice ? <p className="mt-2 text-sm">{notice}</p> : null}
      <ul className="mt-3 space-y-1 text-sm">
        {(list?.ratios ?? []).map((row) => (
          <li key={`${row.channel}-${row.campaign}`}>
            {sourceLabel(row.channel)}
            {row.campaign ? ` · ${row.campaign}` : ""}: ${row.spend} spent
            {row.cost_per_lead ? `, ${row.cost_per_lead} per lead` : ", no leads yet"}
            {row.cac ? `, ${row.cac} to win a job` : ""}
            {row.roas ? `, ${row.roas} back per dollar` : ""}
          </li>
        ))}
      </ul>
    </section>
  );
}
