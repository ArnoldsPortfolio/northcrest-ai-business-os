export type DeskSuggestion = { id: string; title: string; status: "open" | "applied" | "dismissed" };

export type ScheduleFix = { id: string; plan: string; appointmentId: string; status: "open" | "applied" | "dismissed" };

export function decideSuggestion(items: DeskSuggestion[], id: string, choice: "applied" | "dismissed"): DeskSuggestion[] {
  return items.map((item) => (item.id === id && item.status === "open" ? { ...item, status: choice } : item));
}

export function decideFix(items: ScheduleFix[], id: string, choice: "applied" | "dismissed"): ScheduleFix[] {
  return items.map((item) => (item.id === id && item.status === "open" ? { ...item, status: choice } : item));
}

export const SAMPLE_SUGGESTIONS: DeskSuggestion[] = [{ id: "sug-1", title: "Invoice still has a balance", status: "open" }];

export const SAMPLE_FIXES: ScheduleFix[] = [
  { id: "fix-1", plan: "Move visit b to leave a drive gap.", appointmentId: "b", status: "open" },
];
