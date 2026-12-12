export const SECTORS = ["Marketing", "Sales", "Operations", "Finance", "Customer Service"] as const;
export type Sector = (typeof SECTORS)[number];

/** One accent per sector. The studio and the fleet pages read from here so the colors never drift apart. */
export const SECTOR_COLORS: Record<Sector, string> = {
  Marketing: "#f472b6",
  Sales: "#818cf8",
  Operations: "#2dd4bf",
  Finance: "#fbbf24",
  "Customer Service": "#38bdf8",
};

export function isSector(value: string): value is Sector {
  return (SECTORS as readonly string[]).includes(value);
}

export function toSector(value: string): Sector {
  return isSector(value) ? value : "Operations";
}
