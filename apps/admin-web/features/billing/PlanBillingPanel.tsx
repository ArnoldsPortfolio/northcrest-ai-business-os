"use client";

import { Button } from "@/components/ui/button";
import { useSession } from "@/features/shell/session-context";
import { api } from "@/lib/api";
import { useEffect, useState } from "react";
import { PLANS, type SubscriptionSnapshot, checkoutNote, planFromQuery, planName, readProblem, requireStripeUrl, statusNote } from "./plan";

export function PlanBillingPanel({ query = "", compact = false }: { query?: string; compact?: boolean }) {
  const { session } = useSession();
  const params = new URLSearchParams(query);
  const selected = planFromQuery(params);
  const note = checkoutNote(params);
  const [snapshot, setSnapshot] = useState<SubscriptionSnapshot | null>(null);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState("");

  useEffect(() => {
    if (session.role !== "owner") return;
    let live = true;
    api<SubscriptionSnapshot>("/v1/subscription")
      .then((row) => {
        if (live) setSnapshot(row);
      })
      .catch((error: unknown) => {
        if (live) setProblem(readProblem(error instanceof Error ? error.message : ""));
      });
    return () => {
      live = false;
    };
  }, [session.role]);

  if (session.role !== "owner") {
    if (compact) return null;
    return <p className="text-sm text-muted">Only the owner can change the company plan.</p>;
  }

  async function open(path: string, tier?: string) {
    setProblem("");
    setBusy(tier || "portal");
    try {
      const row = await api<{ url: string }>(path, {
        method: "POST",
        body: tier ? JSON.stringify({ plan_tier: tier }) : undefined,
      });
      window.location.assign(requireStripeUrl(row.url));
    } catch (error) {
      setProblem(readProblem(error instanceof Error ? error.message : ""));
      setBusy("");
    }
  }

  const subscribed = snapshot ? !snapshot.can_checkout : false;

  return (
    <section className="glass-card space-y-4 rounded-3xl p-5">
      <div>
        <h2 className="text-base font-medium text-ink">{compact ? "Northcrest plan" : "Plan and billing"}</h2>
        {snapshot ? (
          <p className="mt-1 text-sm text-muted">
            {planName(snapshot.plan_tier)}. {statusNote(snapshot.subscription_status)}
          </p>
        ) : (
          <p className="mt-1 text-sm text-muted">Loading the current plan.</p>
        )}
      </div>
      {compact ? null : (
        <p className="text-sm text-muted">
          Choose Starter, Growth, or Pro. Stripe handles the card, invoices, and cancellation. The plan updates here after Stripe confirms
          the payment.
        </p>
      )}
      {note ? <p className="text-sm text-ink">{note}</p> : null}
      {selected && snapshot?.can_checkout ? (
        <p className="text-sm text-ink">{planName(selected)} is selected. Continue to checkout when you are ready.</p>
      ) : null}
      {selected && subscribed ? (
        <p className="text-sm text-ink">{planName(selected)} is selected. Plan changes happen in billing.</p>
      ) : null}
      {snapshot && !snapshot.stripe_configured ? (
        <p className="text-sm text-muted">Online billing is not turned on yet. Ask your Northcrest admin.</p>
      ) : null}
      {problem ? <p className="text-sm text-ink">{problem}</p> : null}
      <div className="flex flex-wrap gap-2">
        {subscribed ? (
          <Button type="button" disabled={!snapshot?.stripe_configured || busy !== ""} onClick={() => open("/v1/subscription/portal")}>
            {busy === "portal" ? "Opening billing" : "Manage billing"}
          </Button>
        ) : (
          PLANS.map((plan) => {
            const ready = Boolean(snapshot?.stripe_configured && snapshot.prices_configured[plan.id]);
            const emphasized = selected ? selected === plan.id : true;
            return (
              <Button
                key={plan.id}
                type="button"
                variant={emphasized ? "default" : "outline"}
                disabled={!ready || busy !== ""}
                onClick={() => open("/v1/subscription/checkout", plan.id)}
              >
                {busy === plan.id ? "Opening checkout" : `Continue with ${plan.name}`}
              </Button>
            );
          })
        )}
      </div>
      {compact || subscribed ? null : (
        <ul className="space-y-1 text-sm text-muted">
          {PLANS.map((plan) => (
            <li key={plan.id}>
              {plan.name}. {plan.detail}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
