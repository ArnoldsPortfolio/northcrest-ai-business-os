import type { PolicyPage } from "./types";

/** Public carrier page: business contact, unchecked SMS consent, and the required privacy clause. */
export function SmsPolicyScreen({ page }: { page: PolicyPage }) {
  return (
    <main className="mx-auto max-w-2xl space-y-5 px-4 py-10">
      <p className="text-xs uppercase tracking-[0.16em] text-muted">SMS opt-in and privacy</p>
      <h1 className="display text-4xl">{page.legal_business_name}</h1>
      <p className="text-sm text-muted">{page.legal_placeholder}</p>
      <section className="glass-tile space-y-2 rounded-3xl p-5 text-sm">
        <h2 className="text-base font-medium text-ink">Contact</h2>
        <p>{page.business_address}</p>
        <p>
          <a className="text-accent underline" href={page.website_url}>
            {page.website_url}
          </a>
        </p>
        <p>
          {page.contact_name} · {page.contact_email} · {page.contact_phone}
        </p>
        {page.provisioned_phone_number ? <p>Texting number: {page.provisioned_phone_number}</p> : null}
      </section>
      <section className="glass-tile space-y-3 rounded-3xl p-5 text-sm">
        <h2 className="text-base font-medium text-ink">SMS consent</h2>
        <label className="flex items-start gap-3">
          <input type="checkbox" checked={page.consent_checked} readOnly disabled className="mt-1" />
          <span>
            I agree to receive text messages from {page.legal_business_name}. {page.consent_disclosure}
          </span>
        </label>
      </section>
      <section className="glass-tile space-y-2 rounded-3xl p-5 text-sm">
        <h2 className="text-base font-medium text-ink">Privacy</h2>
        <p>{page.privacy_clause}</p>
      </section>
    </main>
  );
}

export function SmsPolicyMissing() {
  return (
    <main className="mx-auto max-w-2xl space-y-3 px-4 py-10">
      <h1 className="display text-4xl">Page not found</h1>
      <p className="text-sm text-muted">This SMS policy link is closed or the address is not right.</p>
    </main>
  );
}
