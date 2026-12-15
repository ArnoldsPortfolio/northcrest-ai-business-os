"use client";

import { useSession } from "@/features/shell/session-context";
import { api } from "@/lib/api";
import { useEffect, useState } from "react";
import { canEditCanvas } from "../monitor/status";
import { channelLabel, ownerTitle } from "../plain-labels";
import type { PaletteItem } from "../view-model";
import { WorkflowPicker } from "./WorkflowPicker";

export type ModuleInfo = {
  id: string;
  name: string;
  department: string;
  summary: string;
  port: string;
  image: string;
  enabled: boolean;
};

export function ModuleDesk() {
  const { session } = useSession();
  const [items, setItems] = useState<ModuleInfo[]>([]);
  const [selected, setSelected] = useState("F2");
  const [error, setError] = useState("");
  const canToggle = session.role === "platform_admin";
  const technical = canEditCanvas(session.role);

  useEffect(() => {
    api<{ items: ModuleInfo[] }>("/v1/workflows/modules")
      .then((page) => setItems(page.items))
      .catch((reason: Error) => setError(reason.message));
  }, []);

  async function toggle(id: string, next: boolean) {
    setError("");
    try {
      const saved = await api<ModuleInfo>(`/v1/platform/workflow-modules/${session.activeTenantId}/${id}`, {
        method: "PUT",
        body: JSON.stringify({ enabled: next }),
      });
      setItems((current) => current.map((item) => (item.id === id ? { ...item, enabled: saved.enabled } : item)));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not change the module");
    }
  }

  const flags = Object.fromEntries(items.map((item) => [item.id, item.enabled]));
  const current = items.find((item) => item.id === selected) ?? items[0];
  return (
    <div className="mb-6 grid gap-4 lg:grid-cols-[220px_minmax(0,1fr)]">
      <WorkflowPicker
        items={items.map(asPalette)}
        selected={current?.id ?? selected}
        onSelect={setSelected}
        enabled={flags}
        canToggle={canToggle}
        technical={technical}
        onToggle={(id, next) => void toggle(id, next)}
      />
      <ModulePanel
        module={current}
        canToggle={canToggle}
        technical={technical}
        onToggle={(id, next) => void toggle(id, next)}
        error={error}
      />
    </div>
  );
}

export function ModulePanel({
  module,
  canToggle,
  technical = false,
  onToggle,
  error,
}: {
  module: ModuleInfo | undefined;
  canToggle: boolean;
  technical?: boolean;
  onToggle?: (id: string, next: boolean) => void;
  error?: string;
}) {
  if (!module) {
    return <p className="text-sm text-muted">Loading modules.</p>;
  }
  return (
    <section className="rounded-3xl border border-line bg-[var(--card)] p-4">
      <h2 className="text-xs font-semibold text-muted">{technical ? "Module" : "Job"}</h2>
      <p className="mt-2 whitespace-normal break-words text-lg">{ownerTitle(module.name, technical)}</p>
      <p className="mt-1 text-sm text-muted">{module.summary}</p>
      <dl className="mt-3 space-y-2 text-xs">
        <div>
          <dt className="text-muted">{technical ? "Port" : "How it sends"}</dt>
          <dd>{channelLabel(module.port, technical)}</dd>
        </div>
        <div>
          <dt className="uppercase tracking-wide text-muted">Status</dt>
          <dd>{module.enabled ? "On" : "Unavailable"}</dd>
        </div>
      </dl>
      {module.enabled ? null : <p className="mt-3 text-sm">This module is off. It will not run and it will not accept a trigger.</p>}
      {canToggle ? (
        <button
          type="button"
          aria-pressed={module.enabled}
          onClick={() => onToggle?.(module.id, !module.enabled)}
          className="mt-4 rounded-full border border-line px-3 py-1 text-xs uppercase tracking-wide"
        >
          {module.enabled ? "Turn off" : "Turn on"}
        </button>
      ) : null}
      {error ? <p className="mt-3 text-sm">{error}</p> : null}
    </section>
  );
}

function asPalette(item: ModuleInfo): PaletteItem {
  return {
    id: item.id,
    name: item.name,
    department: item.department,
    summary: item.summary,
    runnable: false,
    version: "1",
    enabled: false,
    badge: "Coming soon",
  };
}
