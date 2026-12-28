"use client";

import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { useState } from "react";
import { type Automation, CONSENT_WORDS, type TextingStatus, type Thread, type ThreadRow, delayWords } from "./types";

const button = "rounded-full border border-ink/15 px-4 py-2 text-sm text-ink hover:bg-ink/5 disabled:opacity-50";
const field = "min-w-0 rounded-2xl border border-line bg-transparent px-3 py-2 text-sm";

function readable(error: unknown): string {
  const text = error instanceof Error ? error.message : "That did not work";
  try {
    return (JSON.parse(text) as { detail?: string }).detail ?? text;
  } catch {
    return text;
  }
}

/** Automatic and manual texting for leads. Nothing is sent to anyone who has not agreed, or who said STOP. */
export function TextingPanel() {
  const status = useResource<TextingStatus>(() => api("/v1/texting/status"), "texting-status");
  const threads = useResource<{ items: ThreadRow[] }>(() => api("/v1/texting/threads"), "texting-threads", 15000);
  const [open, setOpen] = useState<string | null>(null);
  const [note, setNote] = useState("");

  async function send(path: string, method: string, body: unknown, after?: () => void) {
    setNote("");
    try {
      const result = await api<{ message?: string }>(path, { method, body: JSON.stringify(body) });
      setNote(result.message ?? "Saved");
      after?.();
      status.reload();
      threads.reload();
    } catch (error) {
      setNote(readable(error));
    }
  }

  const info = status.data;
  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="display text-4xl">Texting</h1>
        <p className="mt-1 text-sm text-muted">
          Text new leads automatically and reply by hand. Only people who agreed to texts are ever messaged.
        </p>
      </div>
      {info ? (
        <p className={`rounded-2xl border p-4 text-sm ${info.live ? "border-line" : "border-ink/30 glass-card"}`}>{info.note}</p>
      ) : null}
      {note ? <output className="block text-sm text-ink">{note}</output> : null}

      {info ? (
        <Settings key={JSON.stringify(info.settings)} info={info} save={(body) => send("/v1/texting/settings", "PUT", body)} />
      ) : null}

      {info ? (
        <section aria-label="Automatic texts" className="space-y-3">
          <h2 className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Automatic texts</h2>
          <p className="text-sm text-muted">
            Use {info.fields.map((name) => `{${name}}`).join(", ")} to fill in details. {"{next_step}"} becomes the booked visit (day, time
            and who is coming), or a question about which day works when nothing is booked yet. Every text is off until you turn it on, and
            a text only goes to someone who agreed to be texted.
          </p>
          {info.automations.map((item) => (
            <AutomationCard
              key={`${item.key}${item.body}${item.enabled}${item.delay_minutes}`}
              item={item}
              save={(body) => send(`/v1/texting/automations/${item.key}`, "PUT", body)}
            />
          ))}
          <button type="button" className={button} onClick={() => send("/v1/texting/run", "POST", {})}>
            Send due texts now
          </button>
        </section>
      ) : null}

      <section aria-label="Conversations" className="space-y-2">
        <h2 className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Conversations</h2>
        {threads.data?.items.length === 0 ? <p className="text-sm text-muted">No texts yet.</p> : null}
        <ul className="space-y-2">
          {threads.data?.items.map((row) => (
            <li key={row.key}>
              <button
                type="button"
                disabled={!row.contact_id}
                onClick={() => setOpen(open === row.contact_id ? null : row.contact_id)}
                className="glass-tile flex w-full items-center justify-between gap-3 rounded-2xl px-4 py-3 text-left text-sm"
              >
                <span className="min-w-0">
                  <span className="block font-medium text-ink">{row.name}</span>
                  <span className="block truncate text-muted">{row.last}</span>
                </span>
                {row.unread > 0 ? <span className="rounded-full bg-ink px-2 py-0.5 text-xs text-white">{row.unread} new</span> : null}
              </button>
              {open && open === row.contact_id ? <ThreadView id={open} onSent={threads.reload} /> : null}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function Settings({ info, save }: { info: TextingStatus; save: (body: unknown) => void }) {
  const [form, setForm] = useState(info.settings);
  const set = (name: keyof typeof form) => (event: { target: { value: string } }) => setForm({ ...form, [name]: event.target.value });
  return (
    <section aria-label="Sending settings" className="glass-tile space-y-3 rounded-3xl p-5">
      <h2 className="text-base font-medium text-ink">Sending settings</h2>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1 text-sm text-muted">
          Sending number
          <input value={form.from_number} onChange={set("from_number")} placeholder="303 555 0142" className={`${field} w-full`} />
        </label>
        <label className="space-y-1 text-sm text-muted">
          Business name in texts
          <input value={form.business_name} onChange={set("business_name")} className={`${field} w-full`} />
        </label>
        <label className="space-y-1 text-sm text-muted">
          Quiet hours start
          <input type="time" value={form.quiet_start} onChange={set("quiet_start")} className={`${field} w-full`} />
        </label>
        <label className="space-y-1 text-sm text-muted">
          Quiet hours end
          <input type="time" value={form.quiet_end} onChange={set("quiet_end")} className={`${field} w-full`} />
        </label>
      </div>
      <label className="block space-y-1 text-sm text-muted">
        Reply to HELP (placeholder: your wording or counsel's)
        <input
          value={form.help_reply}
          onChange={set("help_reply")}
          placeholder="Leave empty to send no reply"
          className={`${field} w-full`}
        />
      </label>
      <p className="text-xs text-muted">Times are in {form.timezone}. Texts due during quiet hours wait until they end.</p>
      <button type="button" className={button} onClick={() => save(form)}>
        Save settings
      </button>
      <details className="text-sm text-muted">
        <summary className="cursor-pointer">Webhook addresses for your text provider</summary>
        <p className="mt-2 break-all">Incoming texts: {info.webhooks.incoming}</p>
        <p className="break-all">Delivery receipts: {info.webhooks.status}</p>
      </details>
    </section>
  );
}

function AutomationCard({ item, save }: { item: Automation; save: (body: unknown) => void }) {
  const [body, setBody] = useState(item.body);
  const [enabled, setEnabled] = useState(item.enabled);
  const [delay, setDelay] = useState(item.delay_minutes);
  return (
    <article className="glass-tile space-y-3 rounded-3xl p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-base font-medium text-ink">{item.label}</h3>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={enabled} onChange={(event) => setEnabled(event.target.checked)} />
          {enabled ? "On" : "Off"}
        </label>
      </div>
      <textarea
        aria-label={`${item.label} text`}
        value={body}
        onChange={(event) => setBody(event.target.value)}
        rows={3}
        className={`${field} w-full`}
      />
      <label className="flex flex-wrap items-center gap-2 text-sm text-muted">
        Send after (minutes)
        <input type="number" min={0} value={delay} onChange={(event) => setDelay(Number(event.target.value))} className={`${field} w-28`} />
        <span>{delayWords(delay)}</span>
      </label>
      <button type="button" className={button} onClick={() => save({ enabled, body, delay_minutes: delay })}>
        Save
      </button>
    </article>
  );
}

function ThreadView({ id, onSent }: { id: string; onSent: () => void }) {
  const thread = useResource<Thread>(() => api(`/v1/texting/threads/${id}`), `thread-${id}`);
  const [text, setText] = useState("");
  const [note, setNote] = useState("");
  const data = thread.data;

  async function submit() {
    setNote("");
    try {
      const result = await api<{ message: string }>(`/v1/texting/threads/${id}/send`, {
        method: "POST",
        body: JSON.stringify({ body: text }),
      });
      setNote(result.message);
      setText("");
      thread.reload();
      onSent();
    } catch (error) {
      setNote(readable(error));
    }
  }

  if (!data) return <p className="p-3 text-sm text-muted">Loading…</p>;
  return (
    <div className="mt-2 space-y-3 rounded-2xl border border-line p-4">
      <p className="text-sm">
        <span className="font-medium text-ink">{CONSENT_WORDS[data.consent.state]}</span>
        {data.consent.history[0] ? <span className="block text-muted">{data.consent.history[0].evidence}</span> : null}
      </p>
      <ul className="space-y-2">
        {data.messages.map((message) => (
          <li
            key={message.id}
            className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm ${message.direction === "out" ? "ml-auto bg-ink/10" : "border border-line"}`}
          >
            {message.body}
            <span className="block text-xs text-muted">
              {message.status}
              {message.block_reason ? ` · ${message.block_reason === "no_consent" ? "no consent" : message.block_reason}` : ""}
            </span>
          </li>
        ))}
      </ul>
      <div className="flex gap-2">
        <input
          aria-label="Text message"
          value={text}
          onChange={(event) => setText(event.target.value)}
          className={`${field} flex-1`}
          placeholder="Write a text"
        />
        <button type="button" className={button} disabled={!text.trim()} onClick={submit}>
          Send
        </button>
      </div>
      {note ? <output className="block text-sm text-ink">{note}</output> : null}
    </div>
  );
}
