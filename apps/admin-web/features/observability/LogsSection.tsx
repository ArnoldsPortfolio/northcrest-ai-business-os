import { CATEGORIES, LEVELS, type LogRow } from "./types";

const FIELD = "min-h-10 rounded-xl border border-line bg-[var(--card)] px-3 text-sm";

type Props = {
  count24h: number;
  count7d: number;
  recent: LogRow[];
  runs: LogRow[];
  retentionDays: number;
  level: string;
  category: string;
  onLevel: (value: string) => void;
  onCategory: (value: string) => void;
};

export function LogsSection({ count24h, count7d, recent, runs, retentionDays, level, category, onLevel, onCategory }: Props) {
  return (
    <section className="space-y-3 rounded-2xl border border-line glass-card p-4">
      <h2 className="text-lg font-medium">Errors and script logs</h2>
      <p className="text-sm text-muted">
        {count24h} errors in 24 hours, {count7d} in 7 days. Rows older than {retentionDays} days are pruned.
      </p>
      <div className="flex flex-wrap gap-3">
        <label className="text-sm">
          Level
          <select className={`${FIELD} mt-1 block`} value={level} onChange={(event) => onLevel(event.target.value)}>
            {LEVELS.map((item) => (
              <option key={item || "all"} value={item}>
                {item || "All"}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          Category
          <select className={`${FIELD} mt-1 block`} value={category} onChange={(event) => onCategory(event.target.value)}>
            {CATEGORIES.map((item) => (
              <option key={item || "all"} value={item}>
                {item || "All"}
              </option>
            ))}
          </select>
        </label>
      </div>
      <LogList title="Recent errors" rows={recent} empty="No structured errors in this window." />
      <LogList title="Worker and script runs" rows={runs} empty="No worker runs recorded yet." />
    </section>
  );
}

function LogList({ title, rows, empty }: { title: string; rows: LogRow[]; empty: string }) {
  return (
    <div>
      <h3 className="text-sm font-medium">{title}</h3>
      {rows.length === 0 ? <p className="mt-1 text-sm text-muted">{empty}</p> : null}
      <ul className="mt-2 space-y-2">
        {rows.map((row) => (
          <li key={row.id} className="rounded-xl border border-line px-3 py-2 text-sm">
            <p className="font-medium">
              {row.level} · {row.category} · {row.source}
            </p>
            <p className="text-muted">
              {row.created_at}
              {row.status_code ? ` · ${row.status_code}` : ""}
              {row.duration_ms != null ? ` · ${row.duration_ms} ms` : ""}
              {row.status ? ` · ${row.status}` : ""}
            </p>
            <p>{row.message}</p>
          </li>
        ))}
      </ul>
    </div>
  );
}
