import { Hexagon } from "lucide-react";
import Link from "next/link";
import { CREATE_ACCOUNT, PROMISES, SIGN_IN, TALK } from "../offer";
import { ComparisonTable } from "./ComparisonTable";
import { PricingFaq } from "./PricingFaq";
import { TierCards } from "./TierCards";

/** Public pricing. No session, no desk shell, no card form. */
export function PricingScreen() {
  return (
    <div className="mx-auto min-h-dvh max-w-6xl px-5 pb-24 pt-6 sm:px-8">
      <header className="flex flex-wrap items-center justify-between gap-x-6 gap-y-4">
        <Link href="/pricing" className="flex items-center gap-3" aria-current="page">
          <span className="grid h-11 w-11 place-items-center rounded-2xl bg-accent-strong text-white">
            <Hexagon size={18} strokeWidth={2.4} aria-hidden />
          </span>
          <span className="display text-xl tracking-tight">North Crest</span>
        </Link>
        <nav className="flex flex-wrap items-center gap-x-5 gap-y-2 text-sm" aria-label="Pricing">
          <a href="#plans">Plans</a>
          <a href="#compare">Compare</a>
          <a href="#questions">Questions</a>
          <Link href={SIGN_IN.href}>{SIGN_IN.label}</Link>
          <Link
            href={CREATE_ACCOUNT.href}
            className="inline-flex min-h-10 items-center rounded-full bg-accent-strong px-4 font-medium text-white"
          >
            {CREATE_ACCOUNT.label}
          </Link>
        </nav>
      </header>

      <section className="mx-auto max-w-3xl py-16 text-center sm:py-20">
        <p className="text-sm font-medium text-accent">North Crest Business OS</p>
        <h1 className="display mt-3 text-4xl tracking-tight sm:text-6xl sm:leading-[1.05]">Flat monthly pricing. Unlimited seats.</h1>
        <p className="mx-auto mt-5 max-w-2xl text-base text-muted sm:text-lg">
          One price for the whole shop. Month to month, with no annual lock-in and no per-tech charge. Export your data in one click. Each
          company is one legal entity and one registered texting brand.
        </p>
        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Link
            href={CREATE_ACCOUNT.href}
            className="inline-flex min-h-12 items-center rounded-full bg-accent-strong px-6 font-medium text-white"
          >
            {CREATE_ACCOUNT.label}
          </Link>
          <Link href={TALK.href} className="inline-flex min-h-12 items-center rounded-full border border-line px-6 font-medium glass-card">
            {TALK.label}
          </Link>
        </div>
      </section>

      <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {PROMISES.map((item) => (
          <li key={item.id} className="rounded-3xl p-5 text-left glass-card">
            <p className="font-medium">{item.title}</p>
            <p className="mt-1 text-sm text-muted">{item.detail}</p>
          </li>
        ))}
      </ul>

      <div className="mt-16">
        <TierCards />
      </div>
      <ComparisonTable />
      <PricingFaq />

      <section className="mt-20 rounded-3xl px-6 py-10 text-center glass-card sm:px-10">
        <h2 className="display text-3xl tracking-tight">Open the desk, or have us set it up.</h2>
        <p className="mx-auto mt-3 max-w-xl text-base text-muted">
          Create an account and you land in your own workspace. Send Get started when you want a person to set the company and the plan up,
          including Enterprise.
        </p>
        <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
          <Link
            href={CREATE_ACCOUNT.href}
            className="inline-flex min-h-12 items-center rounded-full bg-accent-strong px-6 font-medium text-white"
          >
            {CREATE_ACCOUNT.label}
          </Link>
          <Link href={TALK.href} className="inline-flex min-h-12 items-center rounded-full border border-line px-6 font-medium">
            {TALK.label}
          </Link>
        </div>
        <p className="mt-6 text-sm">
          <Link href={SIGN_IN.href} className="underline">
            Already have an account? {SIGN_IN.label}
          </Link>
        </p>
      </section>
    </div>
  );
}
