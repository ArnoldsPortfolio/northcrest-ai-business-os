"use client";

import { PageHeader } from "@/components/page-header";
import { useSession } from "@/features/shell/session-context";
import { api } from "@/lib/api";
import { usePorts } from "@/lib/ports";
import { Suspense, useCallback, useEffect, useState } from "react";
import { MetaAdsPanel } from "./MetaAdsPanel";
import {
  type CampaignDto,
  type FormDto,
  type MarketingDto,
  SAMPLE_FORMS,
  SAMPLE_MARKETING,
  campaignLine,
  canSend,
  peopleCount,
  sendLabel,
} from "./marketing";

const BOX = "rounded-xl border border-ink/25 bg-transparent px-3 py-2 text-sm text-ink";
const QUIET = "rounded-xl border border-ink/25 px-4 py-2 text-sm text-ink";
const BUTTON = "rounded-xl bg-accent-strong px-4 py-2 text-sm font-bold text-white disabled:opacity-40";

/** Lead forms that feed Sales, and simple email campaigns to people who agreed to hear from you. */
export function MarketingScreen() {
  const { mock } = usePorts();
  const { session } = useSession();
  const [forms, setForms] = useState<FormDto[] | null>(mock ? SAMPLE_FORMS : null);
  const [data, setData] = useState<MarketingDto | null>(mock ? SAMPLE_MARKETING : null);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  const load = useCallback(() => {
    if (mock) return;
    Promise.all([api<{ items: FormDto[] }>("/v1/forms"), api<MarketingDto>("/v1/marketing")])
      .then(([f, m]) => {
        setForms(f.items);
        setData(m);
      })
      .catch(() => setError("Forms and email are for the owner."));
  }, [mock]);
  useEffect(() => {
    load();
  }, [load]);

  async function call(path: string, method: string, body?: unknown): Promise<boolean> {
    setNote("");
    try {
      await api(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
      load();
      return true;
    } catch (reason) {
      setNote(reason instanceof Error ? friendly(reason.message) : "That did not work.");
      return false;
    }
  }

  return (
    <div className="space-y-8">
      <PageHeader title="Marketing" hint="Meta ads results, forms that turn visitors into leads, and email to people who said yes." />
      {error ? <p className="text-sm text-muted">{error}</p> : null}
      {note ? (
        <p role="alert" className="rounded-xl border border-ink/25 px-3 py-2 text-sm font-medium text-ink">
          {note}
        </p>
      ) : null}
      <Suspense fallback={null}>
        <MetaAdsPanel canManage={session.role === "owner"} />
      </Suspense>
      {forms ? <FormsSection forms={forms} call={call} /> : null}
      {data ? <EmailSection data={data} call={call} /> : null}
    </div>
  );
}

function friendly(raw: string): string {
  try {
    const parsed = JSON.parse(raw) as { detail?: string };
    if (parsed.detail) return parsed.detail;
  } catch {
    // Not JSON: fall through.
  }
  return "That did not work.";
}

type Call = (path: string, method: string, body?: unknown) => Promise<boolean>;

function FormsSection({ forms, call }: { forms: FormDto[]; call: Call }) {
  const [name, setName] = useState("");
  const [updates, setUpdates] = useState(true);
  const [copied, setCopied] = useState("");
  async function copy(text: string, what: string) {
    await navigator.clipboard?.writeText(text).catch(() => undefined);
    setCopied(what);
  }
  return (
    <section aria-label="Forms" className="space-y-3">
      <h2 className="text-lg font-bold text-ink">Forms</h2>
      <p className="text-sm text-muted">
        Share the link or paste the embed on your website. Each answer becomes a lead in Sales, tagged with the form's source.
      </p>
      <ul className="space-y-2">
        {forms.map((form) => (
          <li key={form.id} className="glass-tile space-y-2 rounded-2xl p-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <span className="font-bold text-ink">{form.name}</span>
              <span className="text-xs text-muted">
                {form.submissions} {form.submissions === 1 ? "lead" : "leads"} · source "{form.source}" · {form.active ? "Open" : "Closed"}
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" className={QUIET} onClick={() => void copy(form.link, `${form.id}-link`)}>
                {copied === `${form.id}-link` ? "Link copied" : "Copy link"}
              </button>
              <button type="button" className={QUIET} onClick={() => void copy(form.embed, `${form.id}-embed`)}>
                {copied === `${form.id}-embed` ? "Embed copied" : "Copy embed code"}
              </button>
              <button
                type="button"
                className="rounded-xl border border-ink/25 px-4 py-2 text-sm text-ink"
                onClick={() => void call(`/v1/forms/${form.id}/active`, "POST", { active: !form.active })}
              >
                {form.active ? "Close form" : "Reopen form"}
              </button>
            </div>
          </li>
        ))}
      </ul>
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          void call("/v1/forms", "POST", { name, offer_updates: updates }).then((ok) => ok && setName(""));
        }}
      >
        <label className="text-sm font-medium text-ink">
          New form name
          <input
            className={`${BOX} mt-1 block`}
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Website contact form"
          />
        </label>
        <label className="flex items-center gap-2 pb-2 text-sm text-ink">
          <input type="checkbox" checked={updates} onChange={(event) => setUpdates(event.target.checked)} /> Offer "send me news and offers"
        </label>
        <button type="submit" className={BUTTON} disabled={!name.trim()}>
          Create form
        </button>
      </form>
    </section>
  );
}

function EmailSection({ data, call }: { data: MarketingDto; call: Call }) {
  const [address, setAddress] = useState(data.mailing_address);
  const [lines, setLines] = useState("");
  const [permission, setPermission] = useState(false);
  const [draft, setDraft] = useState({ name: "", subject: "", body: "" });
  return (
    <section aria-label="Email" className="space-y-4">
      <h2 className="text-lg font-bold text-ink">Email campaigns</h2>
      {data.email_ready ? null : (
        <p className="text-sm text-muted">Email sending is not switched on yet. Ask your Northcrest admin to turn it on, then come back.</p>
      )}
      <div className="glass-tile space-y-2 rounded-2xl p-4">
        <label className="block text-sm font-bold text-ink" htmlFor="mail-address">
          Company mailing address
        </label>
        <p className="text-xs text-muted">Every marketing email must show it. Sending stays off until it is filled in.</p>
        <div className="flex gap-2">
          <input
            id="mail-address"
            className={`${BOX} min-w-0 flex-1`}
            value={address}
            onChange={(event) => setAddress(event.target.value)}
            placeholder="1 Main St, Reno NV 89501"
          />
          <button type="button" className={BUTTON} onClick={() => void call("/v1/marketing/settings", "PUT", { mailing_address: address })}>
            Save
          </button>
        </div>
      </div>
      <div className="glass-tile space-y-2 rounded-2xl p-4">
        <h3 className="text-sm font-bold text-ink">
          Subscribers: {data.subscribed} subscribed · {data.unsubscribed} unsubscribed
        </h3>
        <label className="sr-only" htmlFor="people">
          People to add, one per line
        </label>
        <textarea
          id="people"
          rows={4}
          className={`${BOX} w-full`}
          value={lines}
          onChange={(event) => setLines(event.target.value)}
          placeholder={"ann@example.com, Ann Lee\nbo@example.com"}
        />
        <label className="flex items-start gap-2 text-sm text-ink">
          <input type="checkbox" className="mt-1" checked={permission} onChange={(event) => setPermission(event.target.checked)} />
          These people agreed to get email from us.
        </label>
        <button
          type="button"
          className={BUTTON}
          disabled={!permission || peopleCount(lines) === 0}
          onClick={() => void call("/v1/marketing/subscribers", "POST", { lines, permission }).then((ok) => ok && setLines(""))}
        >
          Add {peopleCount(lines) || ""} {peopleCount(lines) === 1 ? "person" : "people"}
        </button>
      </div>
      <div className="space-y-2">
        <h3 className="text-sm font-bold text-ink">Campaigns</h3>
        <ul className="space-y-2">
          {data.campaigns.map((campaign) => (
            <CampaignRow key={campaign.id} campaign={campaign} data={data} call={call} />
          ))}
        </ul>
        <form
          className="glass-tile space-y-2 rounded-2xl p-4"
          onSubmit={(event) => {
            event.preventDefault();
            void call("/v1/marketing/campaigns", "POST", draft).then((ok) => ok && setDraft({ name: "", subject: "", body: "" }));
          }}
        >
          <h4 className="text-sm font-bold text-ink">New campaign</h4>
          <input
            aria-label="Campaign name"
            className={`${BOX} w-full`}
            placeholder="Name (only you see it)"
            value={draft.name}
            onChange={(event) => setDraft({ ...draft, name: event.target.value })}
          />
          <input
            aria-label="Subject"
            className={`${BOX} w-full`}
            placeholder="Subject line"
            value={draft.subject}
            onChange={(event) => setDraft({ ...draft, subject: event.target.value })}
          />
          <textarea
            aria-label="Message"
            rows={5}
            className={`${BOX} w-full`}
            placeholder={"Hi {first_name}, ..."}
            value={draft.body}
            onChange={(event) => setDraft({ ...draft, body: event.target.value })}
          />
          <button type="submit" className={BUTTON} disabled={!draft.name.trim() || !draft.subject.trim() || !draft.body.trim()}>
            Save draft
          </button>
        </form>
      </div>
    </section>
  );
}

function CampaignRow({ campaign, data, call }: { campaign: CampaignDto; data: MarketingDto; call: Call }) {
  const blocked = canSend(campaign, data);
  return (
    <li className="glass-tile space-y-2 rounded-2xl p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-bold text-ink">{campaign.name}</span>
        <span className="text-xs text-muted">{campaignLine(campaign)}</span>
      </div>
      <p className="text-sm text-ink">{campaign.subject}</p>
      {campaign.status === "sent" ? null : (
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="rounded-xl border border-ink/25 px-4 py-2 text-sm text-ink"
            disabled={!data.email_ready}
            onClick={() => void call(`/v1/marketing/campaigns/${campaign.id}/test`, "POST")}
          >
            Send me a test
          </button>
          <button
            type="button"
            className={BUTTON}
            disabled={blocked !== ""}
            onClick={() => {
              if (window.confirm(`Send "${campaign.subject}" to ${data.subscribed} subscribed people?`))
                void call(`/v1/marketing/campaigns/${campaign.id}/send`, "POST");
            }}
          >
            {sendLabel(campaign)}
          </button>
          {blocked ? <span className="text-xs text-muted">{blocked}</span> : null}
        </div>
      )}
    </li>
  );
}
