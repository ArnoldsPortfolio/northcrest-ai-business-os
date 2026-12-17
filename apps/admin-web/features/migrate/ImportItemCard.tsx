"use client";

import type { Sheet } from "./api";
import { type Check, FIELD_LABELS, TARGET_WORDS, type Target, describeSummary } from "./wizard";

export type Item = {
  key: string;
  file: File;
  label: string;
  sheet: Sheet;
  include: boolean;
  target: Target;
  mapping: Record<string, string>;
  check?: Check;
  busy?: boolean;
  error?: string;
};

const select = "min-w-0 rounded-2xl border border-line bg-transparent px-3 py-2 text-sm";

/** One sheet on the check screen: what we found, how columns were matched, and anything that needs a fix. */
export function ImportItemCard({
  item,
  onChange,
}: { item: Item; onChange: (next: { target?: Target; mapping?: Record<string, string> }) => void }) {
  const labels = FIELD_LABELS[item.target];
  const matched = Object.values(item.mapping).filter(Boolean).length;
  return (
    <article className="glass-tile space-y-3 rounded-3xl p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="min-w-0 break-words text-base font-medium text-ink">{item.label}</h3>
        <select
          aria-label={`What ${item.label} contains`}
          value={item.target}
          onChange={(event) => onChange({ target: event.target.value as Target })}
          className={select}
        >
          {(Object.keys(TARGET_WORDS) as Target[]).map((key) => (
            <option key={key} value={key}>
              {TARGET_WORDS[key]}
            </option>
          ))}
        </select>
      </div>
      {item.busy ? <p className="text-sm text-muted">Checking…</p> : null}
      {item.error ? <p className="text-sm text-ink">{item.error}</p> : null}
      {item.check && !item.busy ? <p className="text-sm text-ink">{describeSummary(item.check.summary, item.target)}</p> : null}
      {item.check && item.check.problems.length > 0 ? (
        <details className="text-sm text-muted">
          <summary className="cursor-pointer">Rows that need a fix ({item.check.problems.length})</summary>
          <ul className="mt-2 space-y-1">
            {item.check.problems.map((problem) => (
              <li key={`${problem.row}${problem.message}`}>
                Row {problem.row}: {problem.message}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      <details className="text-sm text-muted">
        <summary className="cursor-pointer">
          How we matched your columns ({matched} of {item.sheet.headers.length})
        </summary>
        <ul className="mt-2 space-y-2">
          {item.sheet.headers.map((header) => (
            <li key={header} className="flex flex-wrap items-center justify-between gap-2">
              <span className="min-w-0 break-words text-ink">{header}</span>
              <select
                aria-label={`Where ${header} goes`}
                value={item.mapping[header] ?? ""}
                onChange={(event) => onChange({ mapping: { ...item.mapping, [header]: event.target.value } })}
                className={select}
              >
                <option value="">Do not bring in</option>
                {Object.entries(labels).map(([field, label]) => (
                  <option key={field} value={field}>
                    {label}
                  </option>
                ))}
              </select>
            </li>
          ))}
        </ul>
      </details>
    </article>
  );
}
