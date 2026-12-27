import { STAGES, type Stage } from "./labels";

type Findable = { stage: string; name: string; phone: string; email: string };

export type StageFilter = "all" | Stage;

export function stageCounts(leads: { stage: string }[]): Record<StageFilter, number> {
  const counts = { all: leads.length, new: 0, contacted: 0, quoted: 0, won: 0, lost: 0 } as Record<StageFilter, number>;
  for (const lead of leads) {
    const key = (STAGES as readonly string[]).includes(lead.stage) ? (lead.stage as Stage) : "new";
    counts[key] += 1;
  }
  return counts;
}

/** Leads for one stage whose name, phone or email contains the words typed. Unknown stages count as New, like the labels do. */
export function filterLeads<T extends Findable>(leads: T[], stage: StageFilter, query: string): T[] {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  return leads.filter((lead) => {
    const known = (STAGES as readonly string[]).includes(lead.stage) ? lead.stage : "new";
    if (stage !== "all" && known !== stage) return false;
    const haystack = `${lead.name} ${lead.phone} ${lead.email}`.toLowerCase();
    return words.every((word) => haystack.includes(word));
  });
}
