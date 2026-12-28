"use client";

import { PageHeader } from "@/components/page-header";
import { useSession } from "@/features/shell/session-context";
import { TeamThreadPanel } from "@/features/team-channels/TeamThreadPanel";
import { api } from "@/lib/api";
import { usePorts } from "@/lib/ports";
import { cn } from "@/lib/utils";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { type CustomerDto, SAMPLE_CUSTOMERS, balanceNote, dollars, lastSeen, matches } from "./customers";

const COLUMNS = ["Customer", "Email", "Phone", "Jobs", "Invoiced", "Balance", "Last activity"];

/** The customer CRM: imported people, plus anyone the company has done business with. */
export function CustomersScreen() {
  const { mock } = usePorts();
  const { session } = useSession();
  const params = useSearchParams();
  const focusContact = params.get("contact");
  const [rows, setRows] = useState<CustomerDto[] | null>(mock ? SAMPLE_CUSTOMERS : null);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [picked, setPicked] = useState<CustomerDto | null>(null);
  const threads = session.features.teammates !== false;

  useEffect(() => {
    if (mock) return;
    api<{ customers: CustomerDto[] }>("/v1/sales/customers")
      .then((body) => setRows(body.customers))
      .catch((reason: Error) =>
        setError(reason.message.includes("owner") ? "Customers is for the owner and the dispatcher." : "Could not load customers."),
      );
  }, [mock]);

  const shown = (rows ?? []).filter((customer) => matches(customer, search) && (!focusContact || customer.id === focusContact));
  const owed = (rows ?? []).reduce((sum, customer) => sum + Number(customer.outstanding), 0);

  return (
    <div className="space-y-4">
      <PageHeader title="Customers" hint="Imported contacts, plus people with a won lead, a sent invoice, or a job." />
      {error ? <p className="text-sm text-muted">{error}</p> : null}
      {rows ? (
        <>
          <dl className="grid grid-cols-2 gap-3 sm:max-w-md">
            <div className="glass-tile rounded-2xl p-3">
              <dt className="text-xs text-muted">Customers</dt>
              <dd className="text-xl font-semibold">{rows.length}</dd>
            </div>
            <div className="glass-tile rounded-2xl p-3">
              <dt className="text-xs text-muted">Still owed</dt>
              <dd className="text-xl font-semibold">{dollars(owed)}</dd>
            </div>
          </dl>
          <input
            type="search"
            aria-label="Search customers"
            placeholder="Search by name, email or phone"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            className="w-full rounded-2xl border border-line bg-transparent px-4 py-2 text-sm sm:max-w-md"
          />
          {rows.length === 0 ? (
            <p className="rounded-2xl border border-line p-4 text-sm text-muted">
              No customers yet. Import contacts, or wait until someone has an invoice, a job, or a won lead.
            </p>
          ) : (
            <div className="glass-tile overflow-x-auto rounded-3xl p-2">
              <table className="w-full min-w-[44rem] border-collapse text-left text-sm">
                <thead>
                  <tr className="text-xs uppercase tracking-wide text-muted">
                    {COLUMNS.map((title) => (
                      <th key={title} scope="col" className="whitespace-nowrap px-4 py-3 font-medium">
                        {title}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {shown.map((customer) => (
                    <tr
                      key={customer.id}
                      id={`customer-${customer.id}`}
                      className={cn("border-t border-ink/10", focusContact === customer.id ? "bg-accent/10" : "")}
                    >
                      <td className="whitespace-nowrap px-4 py-3 font-medium">
                        {customer.full_name}
                        {threads ? (
                          <button
                            type="button"
                            className="ml-2 inline-flex min-h-10 items-center text-xs text-accent"
                            onClick={() => setPicked(customer)}
                          >
                            Team thread
                          </button>
                        ) : null}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">{customer.email || "—"}</td>
                      <td className="whitespace-nowrap px-4 py-3">{customer.phone || "—"}</td>
                      <td className="px-4 py-3">{customer.job_count}</td>
                      <td className="whitespace-nowrap px-4 py-3">{dollars(customer.invoiced)}</td>
                      <td className="whitespace-nowrap px-4 py-3">{balanceNote(customer.outstanding)}</td>
                      <td className="whitespace-nowrap px-4 py-3">{lastSeen(customer.last_activity)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {shown.length === 0 ? <p className="p-4 text-sm text-muted">Nobody matches that search.</p> : null}
            </div>
          )}
          {threads && picked ? <TeamThreadPanel entityType="customer" entityId={picked.id} title={picked.full_name} /> : null}
        </>
      ) : error ? null : (
        <p className="text-sm text-muted">Loading customers…</p>
      )}
    </div>
  );
}
