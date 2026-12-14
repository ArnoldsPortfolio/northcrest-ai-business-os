/** One accent per business sector. The workflow studio is the only desk surface that uses these hues. */

export const WORKFLOW_SECTORS = [
  "Marketing",
  "Sales",
  "Product & Service",
  "Operations",
  "Finance",
  "Human Resources",
  "Information Technology",
  "Legal & Compliance",
] as const;

export type WorkflowSector = (typeof WORKFLOW_SECTORS)[number];

export const SECTOR_COLORS: Record<WorkflowSector, string> = {
  Marketing: "#f472b6",
  Sales: "#818cf8",
  "Product & Service": "#c084fc",
  Operations: "#2dd4bf",
  Finance: "#fbbf24",
  "Human Resources": "#fb7185",
  "Information Technology": "#94a3b8",
  "Legal & Compliance": "#38bdf8",
};

export function sectorColor(department: string): string {
  if (department in SECTOR_COLORS) return SECTOR_COLORS[department as WorkflowSector];
  return "#a1a1aa";
}
