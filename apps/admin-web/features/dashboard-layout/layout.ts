/** Dashboard layout: which widgets show, in what order, and how wide. Kept in the browser. */

export type WidgetId = "kpis" | "volume" | "agents" | "fleet";
export type WidgetSpan = 1 | 2;
export type WidgetSlot = { id: WidgetId; span: WidgetSpan; hidden: boolean };

export const WIDGET_TITLES: Record<WidgetId, string> = {
  kpis: "Key numbers",
  volume: "Volume chart",
  agents: "Agents",
  fleet: "Fleet updates",
};

export const DEFAULT_LAYOUT: WidgetSlot[] = [
  { id: "kpis", span: 2, hidden: false },
  { id: "volume", span: 2, hidden: false },
  { id: "agents", span: 2, hidden: false },
  { id: "fleet", span: 2, hidden: false },
];

export const LAYOUT_KEY = "northcrest.dashboard.layout";

const IDS = new Set<string>(DEFAULT_LAYOUT.map((slot) => slot.id));

/** Keeps saved slots that are still valid, then adds any widget the saved list lacks. */
export function normalizeLayout(raw: unknown): WidgetSlot[] {
  const seen = new Set<string>();
  const kept: WidgetSlot[] = [];
  if (Array.isArray(raw)) {
    for (const item of raw) {
      const slot = item as Partial<WidgetSlot> | null;
      if (!slot || typeof slot.id !== "string" || !IDS.has(slot.id) || seen.has(slot.id)) continue;
      seen.add(slot.id);
      kept.push({ id: slot.id as WidgetId, span: slot.span === 1 ? 1 : 2, hidden: slot.hidden === true });
    }
  }
  const missing = DEFAULT_LAYOUT.filter((slot) => !seen.has(slot.id));
  return [...kept, ...missing];
}

export function moveSlot(layout: WidgetSlot[], from: number, to: number): WidgetSlot[] {
  if (from === to || from < 0 || to < 0 || from >= layout.length || to >= layout.length) return layout;
  const next = [...layout];
  const [slot] = next.splice(from, 1);
  next.splice(to, 0, slot);
  return next;
}

export function patchSlot(layout: WidgetSlot[], id: WidgetId, patch: Partial<Omit<WidgetSlot, "id">>): WidgetSlot[] {
  return layout.map((slot) => (slot.id === id ? { ...slot, ...patch } : slot));
}

export function readLayout(): WidgetSlot[] {
  try {
    const text = window.localStorage.getItem(LAYOUT_KEY);
    return normalizeLayout(text ? JSON.parse(text) : null);
  } catch {
    return DEFAULT_LAYOUT;
  }
}

export function writeLayout(layout: WidgetSlot[]): void {
  try {
    window.localStorage.setItem(LAYOUT_KEY, JSON.stringify(layout));
  } catch {
    // Private mode or full storage: the layout just won't stick.
  }
}
