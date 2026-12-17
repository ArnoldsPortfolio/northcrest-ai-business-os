"use client";

import { useCallback, useEffect, useState } from "react";
import { type PastImport, history, undo } from "./api";
import { errorText } from "./wizard";

const button = "rounded-full border border-ink/15 px-4 py-2 text-sm text-ink hover:bg-ink/5 disabled:opacity-50";

/** Earlier imports, each with an Undo for a few days. */
export function PastImports({ refreshKey }: { refreshKey: number }) {
  const [items, setItems] = useState<PastImport[]>([]);
  const [days, setDays] = useState(7);
  const [note, setNote] = useState("");

  // biome-ignore lint/correctness/useExhaustiveDependencies: refreshKey is the intended trigger
  const load = useCallback(() => {
    history()
      .then((result) => {
        setItems(result.items);
        setDays(result.undo_days);
      })
      .catch(() => setItems([]));
  }, [refreshKey]);

  useEffect(() => {
    load();
  }, [load]);

  async function remove(id: string) {
    setNote("");
    try {
      const result = await undo(id);
      setNote(`Undone. Removed ${result.leads + result.visits} rows and ${result.people} people that came with them.`);
      load();
    } catch (error) {
      setNote(errorText(error));
    }
  }

  if (items.length === 0 && !note) return null;
  return (
    <section aria-label="Past imports" className="space-y-2">
      <h2 className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Past imports</h2>
      <p className="text-sm text-muted">Changed your mind? Any import can be undone for {days} days.</p>
      {note ? <output className="block text-sm text-ink">{note}</output> : null}
      <ul className="space-y-2">
        {items.map((item) => (
          <li key={item.id} className="glass-tile flex flex-wrap items-center justify-between gap-2 rounded-2xl px-4 py-3 text-sm">
            <span>
              <span className="font-medium text-ink">
                {item.status === "undone" ? "Undone" : item.target === "leads" ? `${item.leads} leads` : `${item.visits} visits`}
              </span>
              <span className="text-muted"> · {new Date(item.updated_at).toLocaleDateString([], { month: "short", day: "numeric" })}</span>
            </span>
            {item.can_undo ? (
              <button type="button" className={button} onClick={() => remove(item.id)}>
                Undo
              </button>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
