"use client";

import { api } from "@/lib/api";
import { useEffect, useState } from "react";

export function RecordList({ title, path, empty }: { title: string; path: string; empty: string }) {
  const [items, setItems] = useState<Record<string, string | number | null>[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ items: Record<string, string | number | null>[] }>(path)
      .then((data) => setItems(data.items))
      .catch(() => setError("Could not load this list."));
  }, [path]);

  if (error) return <p>{error}</p>;
  return (
    <section>
      <h1 className="display mb-4 text-4xl">{title}</h1>
      {items.length === 0 ? <p className="text-sm opacity-70">{empty}</p> : null}
      <div className="grid gap-3 md:grid-cols-2">
        {items.map((item) => (
          <article key={String(item.id)} className="rounded-3xl border border-line bg-[var(--card)] p-4 text-sm">
            {Object.entries(item)
              .filter(([key]) => key !== "id")
              .map(([key, value]) => (
                <p key={key}>
                  <span className="opacity-50">{key.replaceAll("_", " ")}: </span>
                  {value === null ? "hidden" : String(value)}
                </p>
              ))}
          </article>
        ))}
      </div>
    </section>
  );
}
