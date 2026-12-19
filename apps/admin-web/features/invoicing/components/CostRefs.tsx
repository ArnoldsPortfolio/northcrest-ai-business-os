"use client";

import { type CostRef, money } from "../finance";

/** The records behind a cost figure. A bill opens its sheet; an expense opens the expense. */
export function CostRefs({ refs, onExpense, onBill }: { refs: CostRef[]; onExpense: (id: string) => void; onBill: (id: string) => void }) {
  if (refs.length === 0) return <p>No records.</p>;
  return (
    <ul className="space-y-0.5">
      {refs.slice(0, 12).map((ref) => (
        <li key={`${ref.source}-${ref.id}`}>
          <button
            type="button"
            className="min-h-8 text-left underline-offset-2 hover:underline"
            onClick={() => (ref.source === "expense" ? onExpense(ref.id) : onBill(ref.id))}
          >
            {ref.label} · {money(ref.amount)}
          </button>
        </li>
      ))}
      {refs.length > 12 ? <li>and {refs.length - 12} more</li> : null}
    </ul>
  );
}
