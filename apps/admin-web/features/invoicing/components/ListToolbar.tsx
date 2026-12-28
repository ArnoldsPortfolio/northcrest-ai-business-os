"use client";

import { FIELD } from "../format";
import type { SortDir, SortKey } from "../lists";

export function ListToolbar<F extends string>({
  filters,
  filter,
  counts,
  onFilter,
  nameLabel,
  names,
  name,
  onName,
  sort,
  dir,
  onSort,
}: {
  filters: { id: F; label: string }[];
  filter: F;
  counts: Record<string, number>;
  onFilter: (id: F) => void;
  nameLabel: string;
  names: string[];
  name: string;
  onName: (value: string) => void;
  sort: SortKey;
  dir: SortDir;
  onSort: (key: SortKey, dir: SortDir) => void;
}) {
  return (
    <div className="mb-3 space-y-2">
      <div role="group" aria-label="Status" className="-mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1 md:flex-wrap md:overflow-visible">
        {filters.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={filter === item.id}
            onClick={() => onFilter(item.id)}
            className={`min-h-9 shrink-0 whitespace-nowrap rounded-full border px-3 text-xs ${filter === item.id ? "border-accent bg-accent-strong text-white" : "border-line text-muted hover:text-ink"}`}
          >
            {item.label} <span className="text-muted">{counts[item.id] ?? 0}</span>
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-end gap-3 [&>label]:min-w-[9rem] [&>label]:flex-1 md:[&>label]:flex-none">
        <label className="text-xs text-muted">
          {nameLabel}
          <select className={`${FIELD} w-full md:w-48`} value={name} onChange={(event) => onName(event.target.value)}>
            <option value="">All</option>
            {names.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-muted">
          Sort by
          <select className={`${FIELD} w-full md:w-40`} value={sort} onChange={(event) => onSort(event.target.value as SortKey, dir)}>
            <option value="due">Due date</option>
            <option value="amount">Amount</option>
            <option value="name">{nameLabel}</option>
            <option value="status">Status</option>
          </select>
        </label>
        <button
          type="button"
          onClick={() => onSort(sort, dir === "asc" ? "desc" : "asc")}
          className="min-h-9 rounded-xl border border-line px-3 text-xs"
          aria-label={`Sort ${dir === "asc" ? "ascending" : "descending"}. Switch.`}
        >
          {dir === "asc" ? "Low to high" : "High to low"}
        </button>
      </div>
    </div>
  );
}
