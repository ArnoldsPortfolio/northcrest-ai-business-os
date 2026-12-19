import { sliceLabel } from "../place";
import { civilLabel } from "../range";
import { type EntryKind, toneClass } from "../tone";

export function DayAgenda({
  day,
  timeZone,
  entries,
  empty,
}: {
  day: string;
  timeZone: string;
  entries: { id: string; title: string; meta: string; startsAt: string; endsAt: string; kind?: EntryKind; onOpen: () => void }[];
  empty: string;
}) {
  return (
    <section aria-label={civilLabel(day, { weekday: "long", month: "long", day: "numeric" })}>
      {entries.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-line px-4 py-8 text-center text-sm text-muted">{empty}</p>
      ) : null}
      <ul className="flex flex-col gap-2">
        {entries.map((entry) => (
          <li key={entry.id}>
            <button
              type="button"
              onClick={entry.onOpen}
              className={`flex w-full flex-col gap-1 rounded-2xl border border-l-4 p-3 text-left sm:flex-row sm:items-start sm:gap-3 ${toneClass(entry.kind)}`}
            >
              <span className="shrink-0 whitespace-nowrap text-xs opacity-70">
                {sliceLabel(entry.startsAt, entry.endsAt, day, timeZone)}
              </span>
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium">{entry.title}</span>
                <span className="block truncate text-xs opacity-70">{entry.meta}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
