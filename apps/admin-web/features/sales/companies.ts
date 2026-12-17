/** Column titles for the Companies CRM. Rows come later; for now the table shows blank rows. */
export const COMPANY_COLUMNS = [
  "Company",
  "Industry",
  "Primary contact",
  "Email",
  "Phone",
  "City",
  "Stage",
  "Owner",
  "Deal value",
  "Last contacted",
] as const;

export type CompanyColumn = (typeof COMPANY_COLUMNS)[number];

export const BLANK_ROWS = 10;

export function blankRows(count: number = BLANK_ROWS): number[] {
  return Array.from({ length: count }, (_, index) => index);
}
