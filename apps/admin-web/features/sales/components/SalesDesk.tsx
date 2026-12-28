"use client";

import { DispatchBoard } from "@/features/dispatch/components/DispatchBoard";
import { PipelineBoard } from "@/features/pipeline/components/PipelineBoard";
import { cn } from "@/lib/utils";
import { useRouter, useSearchParams } from "next/navigation";
import { salesHref, salesView } from "../view";
import { CompaniesTable } from "./CompaniesTable";
import { SalesBoard } from "./SalesBoard";

const VIEWS = [
  { id: "leads", label: "Leads & companies" },
  { id: "pipeline", label: "Pipeline" },
  { id: "calendar", label: "Calendar" },
] as const;

export function SalesDesk() {
  const params = useSearchParams();
  const router = useRouter();
  const view = salesView(params.get("view"));

  return (
    <div className="space-y-4">
      <div role="tablist" aria-label="Sales" className="glass-tile inline-flex max-w-full flex-wrap rounded-full p-1">
        {VIEWS.map((item) => {
          const selected = view === item.id;
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={selected}
              className={cn(
                "min-h-10 rounded-full px-4 py-1.5 text-sm transition-opacity duration-200",
                selected ? "bg-accent-strong text-white" : "text-muted",
              )}
              onClick={() => router.replace(salesHref(item.id))}
            >
              {item.label}
            </button>
          );
        })}
      </div>
      {view === "pipeline" ? <PipelineBoard /> : null}
      {view === "calendar" ? <DispatchBoard /> : null}
      {view === "leads" ? (
        <div className="space-y-8">
          <SalesBoard />
          <CompaniesTable />
        </div>
      ) : null}
    </div>
  );
}
