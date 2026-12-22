import { FAQS } from "../offer";

/** Answers to the objections a shop owner raises before switching. */
export function PricingFaq() {
  return (
    <section id="questions" className="scroll-mt-8 mt-20">
      <h2 className="display text-3xl tracking-tight">Questions</h2>
      <div className="mt-6 grid gap-4 md:grid-cols-2">
        {FAQS.map((item) => (
          <article key={item.id} className="rounded-3xl p-6 glass-card">
            <h3 className="text-lg font-medium">{item.question}</h3>
            <p className="mt-3 text-sm leading-6 text-muted">{item.answer}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
