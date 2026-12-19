"use client";

import type { Vendor } from "@/features/insights/types";
import { money } from "@/features/insights/view";
import { api } from "@/lib/api";
import { Truck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

const input = "mt-1 min-h-11 w-full rounded-xl border border-line px-3 py-2";

export default function VendorsPage() {
  const [items, setItems] = useState<Vendor[]>([]);
  const [note, setNote] = useState("");
  const [form, setForm] = useState({ name: "", category: "", monthly_cost: "", contract_end: "" });

  const load = useCallback(() => {
    api<{ items: Vendor[] }>("/v1/insights/vendors")
      .then((data) => setItems(data.items))
      .catch(() => setNote("Could not load vendors. Owners only."));
  }, []);
  useEffect(load, [load]);

  async function add(event: React.FormEvent) {
    event.preventDefault();
    setNote("");
    try {
      await api("/v1/insights/vendors", {
        method: "POST",
        body: JSON.stringify({ ...form, monthly_cost: Number(form.monthly_cost || 0) }),
      });
      setForm({ name: "", category: "", monthly_cost: "", contract_end: "" });
      load();
    } catch (error) {
      setNote(error instanceof Error ? error.message : "That did not save.");
    }
  }

  async function end(id: string) {
    await api(`/v1/insights/vendors/${id}/end`, { method: "POST" }).catch(() => undefined);
    load();
  }

  const active = items.filter((item) => item.status === "active");
  return (
    <div className="mx-auto grid max-w-4xl gap-6 md:grid-cols-[18rem_minmax(0,1fr)]">
      <form onSubmit={add} className="glass-tile space-y-3 rounded-2xl p-4">
        <h1 className="display flex items-center gap-2 text-2xl">
          <Truck size={22} aria-hidden /> Vendors
        </h1>
        <label className="block text-sm">
          Name
          <input className={input} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        </label>
        <label className="block text-sm">
          What they supply
          <input className={input} value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} />
        </label>
        <label className="block text-sm">
          Monthly cost
          <input
            className={input}
            inputMode="decimal"
            value={form.monthly_cost}
            onChange={(e) => setForm({ ...form, monthly_cost: e.target.value })}
          />
        </label>
        <label className="block text-sm">
          Contract ends (YYYY-MM-DD)
          <input className={input} value={form.contract_end} onChange={(e) => setForm({ ...form, contract_end: e.target.value })} />
        </label>
        <button type="submit" className="rounded-full bg-accent px-4 py-2 text-white">
          Add vendor
        </button>
        {note ? <p className="text-sm text-red-700">{note}</p> : null}
      </form>
      <section aria-label="Vendor list" className="space-y-2">
        <p className="text-sm text-muted">
          {active.length} active · {money(active.reduce((sum, v) => sum + Number(v.monthly_cost), 0))} a month
        </p>
        {items.length === 0 ? <p className="text-sm text-muted">No vendors yet.</p> : null}
        <ul className="space-y-2">
          {items.map((vendor) => (
            <li key={vendor.id} className="glass-tile flex items-center gap-3 rounded-2xl px-4 py-2.5">
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm text-ink">{vendor.name}</span>
                <span className="block text-xs text-muted">
                  {vendor.category || "Vendor"} · {money(Number(vendor.monthly_cost))}/mo ·{" "}
                  {vendor.contract_end ? `ends ${vendor.contract_end}` : "no end date"}
                  {vendor.status === "ended" ? " · ended" : ""}
                </span>
              </span>
              {vendor.status === "active" ? (
                <button
                  type="button"
                  onClick={() => end(vendor.id)}
                  className="h-8 rounded-full border border-ink/20 px-3 text-xs text-ink hover:bg-ink/10"
                >
                  Mark ended
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
