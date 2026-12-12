import { SECTORS, type Sector } from "@/features/shared/sectors";
import type { FleetUpdate } from "./types";

export type SectorFeed = { sector: Sector; updates: FleetUpdate[]; needsAttention: boolean };

export function groupBySector(updates: FleetUpdate[]): SectorFeed[] {
  return SECTORS.map((sector) => {
    const rows = updates.filter((update) => update.sector === sector);
    return { sector, updates: rows, needsAttention: rows.some((row) => row.status !== "ok") };
  });
}

export function engineerUpdates(updates: FleetUpdate[]): FleetUpdate[] {
  return updates.filter((update) => update.actorKind === "engineer").sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt));
}

export type EngineerSummary = { name: string; updateCount: number; lastSummary: string; lastAt: string; sectors: Sector[] };

export function summarizeEngineers(updates: FleetUpdate[]): EngineerSummary[] {
  const byName = new Map<string, EngineerSummary>();
  for (const update of engineerUpdates(updates)) {
    const existing = byName.get(update.actorName);
    if (!existing) {
      byName.set(update.actorName, {
        name: update.actorName,
        updateCount: 1,
        lastSummary: update.summary,
        lastAt: update.createdAt,
        sectors: [update.sector],
      });
      continue;
    }
    existing.updateCount += 1;
    if (!existing.sectors.includes(update.sector)) existing.sectors.push(update.sector);
  }
  return [...byName.values()];
}

export type NotificationItem = { id: string; title: string; detail: string; tone: "warn" | "bad"; at: string; sector: Sector };

/** Anything that is not "ok" becomes a notification, newest first. */
export function toNotifications(updates: FleetUpdate[]): NotificationItem[] {
  return updates
    .filter((update) => update.status !== "ok")
    .sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt))
    .map((update) => ({
      id: update.id,
      title: `${update.actorName} · ${update.sector}`,
      detail: update.summary,
      tone: update.status === "error" ? "bad" : "warn",
      at: update.createdAt,
      sector: update.sector,
    }));
}
