export type CustomerDto = {
  id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  job_count: number;
  invoiced: string;
  outstanding: string;
  last_activity: string | null;
};

const dash = "—";

export function dollars(value: string | number): string {
  const amount = Number(value);
  return Number.isNaN(amount) ? dash : `$${amount.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;
}

export function lastSeen(iso: string | null): string {
  if (!iso) return dash;
  const when = new Date(iso);
  return Number.isNaN(when.getTime()) ? dash : when.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

/** Plain-words status for the money a customer still owes. */
export function balanceNote(outstanding: string | number): string {
  return Number(outstanding) > 0 ? `${dollars(outstanding)} owed` : "Paid up";
}

/** Filter by name, email or phone digits. An empty search keeps everyone. */
export function matches(customer: CustomerDto, search: string): boolean {
  const term = search.trim().toLowerCase();
  if (!term) return true;
  const digits = term.replace(/\D/g, "");
  return (
    customer.full_name.toLowerCase().includes(term) ||
    (customer.email ?? "").toLowerCase().includes(term) ||
    (digits.length > 0 && (customer.phone ?? "").replace(/\D/g, "").includes(digits))
  );
}

/** Fictional customers for the demo. */
export const SAMPLE_CUSTOMERS: CustomerDto[] = [
  {
    id: "s1",
    full_name: "Avery Collins",
    email: "avery@example.com",
    phone: "(702) 555-0142",
    job_count: 4,
    invoiced: "6200",
    outstanding: "0",
    last_activity: "2026-12-10T10:00:00Z",
  },
  {
    id: "s2",
    full_name: "Morgan Reyes",
    email: "morgan@example.com",
    phone: "(702) 555-0119",
    job_count: 2,
    invoiced: "1850",
    outstanding: "850",
    last_activity: "2026-12-14T10:00:00Z",
  },
  {
    id: "s3",
    full_name: "Taylor Brooks",
    email: "taylor@example.com",
    phone: "(702) 555-0188",
    job_count: 1,
    invoiced: "420",
    outstanding: "0",
    last_activity: "2026-11-30T10:00:00Z",
  },
];
