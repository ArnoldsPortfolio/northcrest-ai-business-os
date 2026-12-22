export type SalesView = "leads" | "pipeline" | "calendar";

/** Sales opens on Leads and companies together. Old links to ?view=companies land there too. */
export function salesView(value: string | null): SalesView {
  if (value === "pipeline" || value === "calendar") return value;
  return "leads";
}

export function salesHref(view: SalesView): string {
  return view === "leads" ? "/sales" : `/sales?view=${view}`;
}
