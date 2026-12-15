/** Offer ids from first-run setup. The canvas still selects a catalog graph by its own key. */

const FOCUS: Record<string, string> = {
  leads: "F1",
  visits: "F5",
  bills: "F10",
  reviews: "F12",
};

export function canvasNodeForFocus(focus: string): string {
  return FOCUS[focus] ?? "F1";
}
