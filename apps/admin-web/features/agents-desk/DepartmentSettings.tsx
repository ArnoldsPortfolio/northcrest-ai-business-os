"use client";

import { canUseAssistant } from "@/features/assistant/access";
import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { useEffect, useState } from "react";

export function DepartmentSettings() {
  const { assistant } = usePorts();
  const { session } = useSession();
  const allowed = canUseAssistant(session.role);
  const [options, setOptions] = useState<{ key: string; name: string; enabled: boolean }[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!allowed) return;
    let cancelled = false;
    assistant
      .agents()
      .then((catalog) => {
        if (cancelled) return;
        setOptions(catalog.departments.map((department) => ({ key: department.key, name: department.name, enabled: department.enabled })));
      })
      .catch(() => {
        if (!cancelled) setError("Department agents could not be loaded.");
      });
    return () => {
      cancelled = true;
    };
  }, [allowed, assistant]);

  if (!allowed) return null;

  async function toggle(key: string, next: boolean) {
    const previous = options;
    const updated = options.map((option) => (option.key === key ? { ...option, enabled: next } : option));
    setOptions(updated);
    setError("");
    try {
      const saved = await assistant.saveDepartments(updated.filter((option) => option.enabled).map((option) => option.key));
      setOptions(saved.departments.map((department) => ({ key: department.key, name: department.name, enabled: department.enabled })));
    } catch (reason) {
      setOptions(previous);
      setError(reason instanceof Error ? reason.message : "Department agents were not saved.");
    }
  }

  return (
    <fieldset className="rounded-2xl border border-line p-4">
      <legend className="px-1 text-sm font-medium">Department agents</legend>
      <p className="mb-3 text-sm text-muted">
        Choose which departments appear on the Agents tab. The Personal Assistant stays on. Sub-agents follow their department.
      </p>
      <ul className="space-y-2">
        {options.map((option) => (
          <li key={option.key}>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={option.enabled} onChange={(event) => void toggle(option.key, event.target.checked)} />
              {option.name}
            </label>
          </li>
        ))}
      </ul>
      {options.length === 0 ? <p className="text-sm text-muted">No departments loaded.</p> : null}
      {error ? <p className="mt-2 text-xs text-muted">{error}</p> : null}
    </fieldset>
  );
}
