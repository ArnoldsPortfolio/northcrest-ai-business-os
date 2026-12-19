"use client";

import { Button } from "@/components/ui/button";
import { type DiscountOffer, money } from "../finance";
import { shortDate } from "../format";

export function DiscountPanel({
  offers,
  missed,
  potential,
  onOpen,
}: { offers: DiscountOffer[]; missed: number; potential: number; onOpen: (id: string) => void }) {
  return (
    <section aria-label="Early-pay discounts">
      <h2 className="mb-1 text-sm font-medium">Early-pay discounts</h2>
      <p className="mb-2 text-xs text-muted">
        Bills whose terms give a discount for paying early, such as 2/10 net 30. The deadline counts from the day the bill was received.
        Paying early is your call: check your cash first.
      </p>
      {offers.length === 0 ? (
        <p className="rounded-2xl border border-line px-4 py-3 text-sm text-muted">
          No open bill has early-pay terms. Terms are read from the invoice text, or you can set them on a supplier invoice.
          {missed ? ` ${missed} bill${missed === 1 ? "" : "s"} passed the discount deadline.` : ""}
        </p>
      ) : (
        <>
          <p className="mb-2 text-sm">
            {money(potential)} can still be saved. {missed ? `${missed} other bill${missed === 1 ? "" : "s"} passed the deadline.` : ""}
          </p>
          <ul className="divide-y divide-line rounded-2xl border border-line">
            {offers.map((offer) => (
              <li key={offer.id} className="flex flex-wrap items-center justify-between gap-2 px-4 py-3">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium">
                    {offer.supplier} <span className="text-xs font-normal text-muted">{offer.number}</span>
                  </p>
                  <p className="text-xs text-muted">
                    Pay by {shortDate(offer.deadline)} (
                    {offer.daysLeft === 0 ? "today" : `${offer.daysLeft} day${offer.daysLeft === 1 ? "" : "s"} left`}) to save{" "}
                    {money(offer.saving)} of {money(offer.amount)}, {offer.pct}% off.
                    {offer.annualized !== null ? ` Like earning ${offer.annualized}% a year on the money you pay early.` : ""}
                  </p>
                  {offer.hold ? <p className="text-xs">{offer.hold}</p> : null}
                </div>
                <Button type="button" size="sm" variant="outline" onClick={() => onOpen(offer.id)}>
                  Open bill
                </Button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
