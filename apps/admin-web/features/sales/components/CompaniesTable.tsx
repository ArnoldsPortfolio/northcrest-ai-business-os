"use client";

import { api } from "@/lib/api";
import { usePorts } from "@/lib/ports";
import { useEffect, useState } from "react";
import { BLANK_ROWS, COMPANY_COLUMNS, type CompanyDto, blankRows, companyRow } from "../companies";
import { SAMPLE_COMPANIES } from "../company-samples";

/** Companies CRM. Saved companies fill the rows. With none saved yet, the table shows blank placeholder rows. */
export function CompaniesTable() {
  const { mock } = usePorts();
  const [saved, setSaved] = useState<CompanyDto[] | null>(null);
  useEffect(() => {
    if (mock) return;
    let cancelled = false;
    api<{ companies: CompanyDto[] }>("/v1/sales/companies")
      .then((body) => {
        if (!cancelled) setSaved(body.companies);
      })
      .catch(() => {
        if (!cancelled) setSaved([]);
      });
    return () => {
      cancelled = true;
    };
  }, [mock]);
  const rows = saved ?? [];
  return (
    <section aria-label="Companies" className="space-y-3">
      <div>
        <h1 className="text-lg font-semibold">Companies</h1>
        <p className="text-sm text-muted">
          Every company you work with, in one place.{" "}
          {mock
            ? "These are sample companies for the demo."
            : rows.length > 0
              ? "Companies you add, or ask your assistant to add, show up here."
              : "Ask your assistant to add a company and it will show up here."}
        </p>
      </div>
      <div className="glass-tile overflow-x-auto rounded-3xl p-2">
        <table className="w-full min-w-[60rem] border-collapse text-left text-sm">
          <thead>
            <tr className="text-xs uppercase tracking-wide text-muted">
              {COMPANY_COLUMNS.map((title) => (
                <th key={title} scope="col" className="whitespace-nowrap px-4 py-3 font-medium">
                  {title}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {mock
              ? SAMPLE_COMPANIES.map((company) => (
                  <tr key={company.Company} className="border-t border-ink/10">
                    {COMPANY_COLUMNS.map((title) => (
                      <td key={title} className={`whitespace-nowrap px-4 py-3 ${title === "Company" ? "font-medium" : ""}`}>
                        {company[title]}
                      </td>
                    ))}
                  </tr>
                ))
              : null}
            {rows.map((company) => {
              const row = companyRow(company);
              return (
                <tr key={company.id} className="border-t border-ink/10">
                  {COMPANY_COLUMNS.map((title) => (
                    <td key={title} className={`whitespace-nowrap px-4 py-3 ${title === "Company" ? "font-medium" : ""}`}>
                      {row[title]}
                    </td>
                  ))}
                </tr>
              );
            })}
            {(mock || rows.length > 0 ? [] : blankRows(BLANK_ROWS)).map((row) => (
              <tr key={row} className="border-t border-ink/10">
                {COMPANY_COLUMNS.map((title) => (
                  <td key={title} className="h-12 px-4">
                    <span className="sr-only">{title} is empty</span>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
