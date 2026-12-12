"use client";

import { api } from "@/lib/api";
import { useEffect, useState } from "react";

export default function AgentsPage() {
  const [rows, setRows] = useState<Record<string, string>[]>([]);

  useEffect(() => {
    api<{ metrics: Record<string, string>[] }>("/v1/dashboard").then((data) => setRows(data.metrics));
  }, []);

  return (
    <div>
      <h1 className="display mb-4 text-4xl">Agent fleet</h1>
      <ul className="space-y-2">
        {rows.map((row) => (
          <li key={row.agent_key} className="flex items-center justify-between rounded-2xl border border-line bg-[var(--card)] px-4 py-3">
            <span>
              {row.display_name}
              <span className="ml-2 text-xs opacity-60">{row.sector}</span>
            </span>
            <span className="text-sm">{row.status}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
