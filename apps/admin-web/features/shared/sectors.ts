export const SECTORS = ["Marketing", "Sales", "Operations", "Finance", "Customer Service"] as const;
export type Sector = (typeof SECTORS)[number];

export function isSector(value: string): value is Sector {
  return (SECTORS as readonly string[]).includes(value);
}

export function toSector(value: string): Sector {
  return isSector(value) ? value : "Operations";
}
