export type SalesView = "companies" | "leads" | "pipeline";

/** The Sales tab opens on the Companies CRM. */
export function salesView(value: string | null): SalesView {
  if (value === "leads" || value === "pipeline") return value;
  return "companies";
}

export function salesHref(view: SalesView): string {
  return view === "companies" ? "/sales" : `/sales?view=${view}`;
}
