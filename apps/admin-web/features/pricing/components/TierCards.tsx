import { Check } from "lucide-react";
import Link from "next/link";
import { PLANS, priceAmount, priceNote, usageLine } from "../offer";

/** The four published plans and the one action on each card. */
export function TierCards() {
  return (
    <section id="plans" className="scroll-mt-8">
      <h2 className="display text-3xl tracking-tight">Plans</h2>
      <p className="mt-2 max-w-2xl text-base text-muted">
        Same seats on every plan. The difference is which modules are on, and how much SMS, email, AI, and voice the month includes.
      </p>
      <div className="mt-8 grid gap-4 pt-3 md:grid-cols-2 xl:grid-cols-4">
        {PLANS.map((plan) => (
          <article
            key={plan.id}
            className={`relative flex flex-col rounded-3xl p-6 glass-card ${plan.popular ? "ring-2 ring-accent" : ""}`}
          >
            {plan.popular ? (
              <p className="absolute -top-3 left-6 rounded-full bg-accent-strong px-3 py-1 text-xs font-medium text-white">Most popular</p>
            ) : null}
            <h3 className="display text-2xl tracking-tight">{plan.name}</h3>
            <p className="mt-1 min-h-10 text-sm text-muted">{plan.audience}</p>
            <p className="display mt-4 text-4xl tracking-tight">{priceAmount(plan)}</p>
            <p className="text-sm text-muted">{priceNote(plan)}</p>
            <ul className="mt-5 flex-1 space-y-2 text-sm">
              {plan.highlights.map((line) => (
                <li key={line} className="flex gap-2">
                  <Check size={16} className="mt-0.5 shrink-0 text-accent" aria-hidden />
                  <span>{line}</span>
                </li>
              ))}
            </ul>
            {plan.usage ? <p className="mt-4 text-sm text-muted">{usageLine(plan)}</p> : null}
            <Link
              href={plan.cta.href}
              className="mt-6 inline-flex min-h-12 items-center justify-center rounded-full bg-accent-strong px-4 text-base font-medium text-white"
            >
              {plan.cta.label}
            </Link>
          </article>
        ))}
      </div>
      <p className="mt-6 max-w-3xl text-sm text-muted">
        Create an account to open your workspace today. This page does not take a card. When you want a paid plan on the company, tell us on{" "}
        <Link href="/get-started" className="underline">
          Get started
        </Link>
        .
      </p>
    </section>
  );
}
