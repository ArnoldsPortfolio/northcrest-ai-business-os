export type EntryKind = "job" | "team" | "personal" | "goal";

export const KIND_LABEL: Record<EntryKind, string> = {
  job: "Technician job",
  team: "Team meeting",
  personal: "Personal",
  goal: "Quarterly goal",
};

const TONE: Record<EntryKind, string> = {
  job: "border-sky-500 bg-sky-100 text-sky-950 hover:bg-sky-200 dark:bg-sky-950/60 dark:text-sky-100",
  team: "border-violet-500 bg-violet-100 text-violet-950 hover:bg-violet-200 dark:bg-violet-950/60 dark:text-violet-100",
  personal: "border-emerald-500 bg-emerald-100 text-emerald-950 hover:bg-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-100",
  goal: "border-amber-500 bg-amber-100 text-amber-950 hover:bg-amber-200 dark:bg-amber-950/60 dark:text-amber-100",
};

const DOT: Record<EntryKind, string> = {
  job: "bg-sky-500",
  team: "bg-violet-500",
  personal: "bg-emerald-500",
  goal: "bg-amber-500",
};

export function toneClass(kind: EntryKind | undefined): string {
  return kind ? TONE[kind] : "border-ink/40 bg-[var(--card)] hover:bg-ink/5";
}

export function dotClass(kind: EntryKind): string {
  return DOT[kind];
}
