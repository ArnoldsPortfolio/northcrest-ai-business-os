"use client";

import { usePorts } from "@/lib/ports";
import { BLANK_ROWS, COMPANY_COLUMNS, blankRows } from "../companies";
import { SAMPLE_COMPANIES } from "../company-samples";

/** Companies CRM. Column titles are set; the rows are blank placeholders until company records are connected. */
export function CompaniesTable() {
  const { mock } = usePorts();
  return (
    <section aria-label="Companies" className="space-y-3">
      <div>
        <h1 className="text-lg font-semibold">Companies</h1>
        <p className="text-sm text-muted">
          Every company you work with, in one place.{" "}
          {mock ? "These are sample companies for the demo." : "Rows will fill in once companies are added."}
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
            {(mock ? [] : blankRows(BLANK_ROWS)).map((row) => (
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
