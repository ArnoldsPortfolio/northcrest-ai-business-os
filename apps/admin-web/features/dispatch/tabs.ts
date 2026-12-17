import type { CalendarTab, TabSettings } from "./types";

export const CALENDAR_TABS: CalendarTab[] = ["jobs", "meetings", "goals", "personal", "all"];

export const TAB_LABEL: Record<CalendarTab, string> = {
  jobs: "Technician jobs",
  meetings: "Team meetings",
  goals: "Quarterly goals",
  personal: "Personal",
  all: "All",
};

export const DEFAULT_TABS: TabSettings = {
  tabs: ["jobs", "meetings", "goals", "personal", "all"],
  defaultTab: "jobs",
};

export type TabRow = { id: CalendarTab; on: boolean };

export function isCalendarTab(value: string): value is CalendarTab {
  return (CALENDAR_TABS as string[]).includes(value);
}

export function parseTabs(tabs: string[], defaultTab: string): TabSettings {
  const ordered: CalendarTab[] = [];
  for (const tab of tabs) {
    if (!isCalendarTab(tab) || ordered.includes(tab)) continue;
    ordered.push(tab);
  }
  if (ordered.length === 0) return { tabs: [...DEFAULT_TABS.tabs], defaultTab: DEFAULT_TABS.defaultTab };
  const chosen = isCalendarTab(defaultTab) && ordered.includes(defaultTab) ? defaultTab : ordered[0];
  return { tabs: ordered, defaultTab: chosen };
}

export function rowsFromSettings(settings: TabSettings): TabRow[] {
  const on = settings.tabs.map((id) => ({ id, on: true }));
  const off = CALENDAR_TABS.filter((id) => !settings.tabs.includes(id)).map((id) => ({ id, on: false }));
  return [...on, ...off];
}

export function settingsFromRows(rows: TabRow[], defaultTab: CalendarTab): TabSettings | null {
  const tabs = rows.filter((row) => row.on).map((row) => row.id);
  if (tabs.length === 0) return null;
  const chosen = tabs.includes(defaultTab) ? defaultTab : tabs[0];
  return { tabs, defaultTab: chosen };
}

export function moveRow(rows: TabRow[], index: number, direction: -1 | 1): TabRow[] {
  const next = index + direction;
  if (next < 0 || next >= rows.length) return rows;
  const copy = rows.slice();
  const [row] = copy.splice(index, 1);
  copy.splice(next, 0, row);
  return copy;
}
