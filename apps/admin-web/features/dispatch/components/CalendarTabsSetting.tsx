"use client";

import { Button } from "@/components/ui/button";
import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { ChevronDown, ChevronUp } from "lucide-react";
import { useEffect, useState } from "react";
import { canManageDispatch } from "../access";
import { TAB_LABEL, type TabRow, moveRow, rowsFromSettings, settingsFromRows } from "../tabs";
import type { CalendarTab } from "../types";

/** Company-wide tab layout. Stored on the tenant, so every staff member sees the same board. */
export function CalendarTabsSetting({ onSaved }: { onSaved?: () => void }) {
  const { dispatch } = usePorts();
  const { session } = useSession();
  const [rows, setRows] = useState<TabRow[] | null>(null);
  const [defaultTab, setDefaultTab] = useState<CalendarTab>("jobs");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [pending, setPending] = useState(false);
  const manage = canManageDispatch(session.role);

  useEffect(() => {
    dispatch
      .loadTabs()
      .then((tabs) => {
        setRows(rowsFromSettings(tabs));
        setDefaultTab(tabs.defaultTab);
      })
      .catch(() => setError("The dispatch calendar settings could not load."));
  }, [dispatch]);

  if (error) return <p className="text-sm text-ink">{error}</p>;
  if (!rows) return <p className="text-sm text-muted">Loading dispatch calendar…</p>;

  const draft = settingsFromRows(rows, defaultTab);
  const summary = rows
    .filter((row) => row.on)
    .map((row) => TAB_LABEL[row.id])
    .join(", ");

  async function save() {
    if (!draft) return;
    setPending(true);
    setSaved(false);
    setError("");
    try {
      const next = await dispatch.saveTabs(draft);
      setRows(rowsFromSettings(next));
      setDefaultTab(next.defaultTab);
      setSaved(true);
      onSaved?.();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The layout could not be saved");
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="rounded-3xl border border-line bg-[var(--card)] p-4">
      <h2 className="text-sm font-medium">Dispatch calendar</h2>
      <p className="mt-1 text-xs text-muted">
        These tabs are shared by the company. Everyone on this tenant sees the same order, and the default tab opens first.
      </p>
      {manage ? (
        <LayoutEditor
          rows={rows}
          defaultTab={draft?.defaultTab ?? defaultTab}
          pending={pending}
          canSave={draft !== null}
          onRows={setRows}
          onDefault={setDefaultTab}
          onSave={save}
        />
      ) : (
        <p className="mt-3 text-sm">Showing {summary || "no tabs"}.</p>
      )}
      {saved ? <p className="mt-2 text-xs text-muted">Saved for the company.</p> : null}
      {error ? <p className="mt-2 text-sm text-ink">{error}</p> : null}
    </section>
  );
}

function LayoutEditor({
  rows,
  defaultTab,
  pending,
  canSave,
  onRows,
  onDefault,
  onSave,
}: {
  rows: TabRow[];
  defaultTab: CalendarTab;
  pending: boolean;
  canSave: boolean;
  onRows: (rows: TabRow[]) => void;
  onDefault: (tab: CalendarTab) => void;
  onSave: () => void;
}) {
  const enabled = rows.filter((row) => row.on).map((row) => row.id);
  return (
    <div className="mt-3 space-y-3">
      <fieldset className="space-y-2">
        <legend className="text-xs text-muted">Tabs, in order</legend>
        {rows.map((row, index) => (
          <div key={row.id} className="flex items-center gap-2">
            <label className="flex flex-1 items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={row.on}
                onChange={() => onRows(rows.map((item) => (item.id === row.id ? { ...item, on: !item.on } : item)))}
              />
              {TAB_LABEL[row.id]}
            </label>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Move ${TAB_LABEL[row.id]} up`}
              onClick={() => onRows(moveRow(rows, index, -1))}
            >
              <ChevronUp size={14} />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label={`Move ${TAB_LABEL[row.id]} down`}
              onClick={() => onRows(moveRow(rows, index, 1))}
            >
              <ChevronDown size={14} />
            </Button>
          </div>
        ))}
      </fieldset>
      <label className="block text-sm">
        Default tab
        <select
          className="mt-1 w-full rounded-xl border border-line bg-[var(--card)] px-3 py-2 text-sm"
          value={defaultTab}
          onChange={(event) => onDefault(event.target.value as CalendarTab)}
        >
          {enabled.map((tab) => (
            <option key={tab} value={tab}>
              {TAB_LABEL[tab]}
            </option>
          ))}
        </select>
      </label>
      <Button type="button" size="sm" disabled={!canSave || pending} onClick={onSave}>
        {pending ? "Saving" : "Save layout"}
      </Button>
      {canSave ? null : <p className="text-xs text-muted">Choose at least one tab.</p>}
    </div>
  );
}
