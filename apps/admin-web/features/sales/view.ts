export type SalesView = "leads" | "pipeline";

export function salesView(value: string | null): SalesView {
  return value === "pipeline" ? "pipeline" : "leads";
}

export function salesHref(view: SalesView): string {
  return view === "pipeline" ? "/sales?view=pipeline" : "/sales";
}
