export type SalesView = "leads" | "pipeline";

/** Sales opens on Leads and companies together. Old links to ?view=companies land there too. */
export function salesView(value: string | null): SalesView {
  return value === "pipeline" ? "pipeline" : "leads";
}

export function salesHref(view: SalesView): string {
  return view === "leads" ? "/sales" : `/sales?view=${view}`;
}
