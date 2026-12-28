"use client";

import { Button } from "@/components/ui/button";
import { useSession } from "@/features/shell/session-context";
import { api } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";
import {
  FEEDBACK_CATEGORIES,
  type FeedbackFields,
  type FeedbackRow,
  blankFeedback,
  canSeeCompanyFeedback,
  categoryLabel,
  feedbackProblem,
  friendlyFeedbackError,
} from "./view";

const FIELD = "min-h-11 w-full rounded-xl border border-line bg-[var(--card)] px-3 text-base";
const LABEL = "block space-y-1.5 text-sm font-medium";

/** Signed-in desk page: send a note about the product, then see what you (or the company) already sent. */
export function FeedbackScreen() {
  const { session } = useSession();
  const companyView = canSeeCompanyFeedback(session.role);
  const [fields, setFields] = useState<FeedbackFields>(blankFeedback);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const [done, setDone] = useState(false);
  const [rows, setRows] = useState<FeedbackRow[] | null>(null);
  const [listError, setListError] = useState("");

  const load = useCallback(() => {
    api<{ items: FeedbackRow[] }>("/v1/feedback")
      .then((data) => {
        setRows(data.items);
        setListError("");
      })
      .catch(() => setListError("Could not load earlier notes."));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const problem = feedbackProblem(fields);
    if (problem) {
      setError(problem);
      return;
    }
    setError("");
    setPending(true);
    try {
      await api("/v1/feedback", {
        method: "POST",
        body: JSON.stringify({
          rating: fields.rating,
          category: fields.category,
          message: fields.message.trim(),
        }),
      });
      setDone(true);
      setFields(blankFeedback);
      load();
    } catch (reason) {
      setError(friendlyFeedbackError(reason instanceof Error ? reason.message : ""));
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="mx-auto max-w-xl space-y-8">
      <header className="space-y-2">
        <h1 className="display text-4xl">Tell us what you think.</h1>
        <p className="text-sm text-muted">
          A score is optional. The note is the part we read. We use this to decide what to fix or build next.
        </p>
      </header>
      {done ? (
        <div className="glass-card space-y-3 rounded-2xl border border-line p-5">
          <p className="text-base">Thanks, we have it.</p>
          <p className="text-sm text-muted">Your note is saved. You can send another whenever something else comes up.</p>
          <Button type="button" variant="outline" onClick={() => setDone(false)}>
            Send another
          </Button>
        </div>
      ) : (
        <FeedbackForm fields={fields} error={error} pending={pending} onChange={setFields} onSubmit={submit} />
      )}
      <FeedbackList rows={rows} error={listError} companyView={companyView} />
    </div>
  );
}

function FeedbackForm({
  fields,
  error,
  pending,
  onChange,
  onSubmit,
}: {
  fields: FeedbackFields;
  error: string;
  pending: boolean;
  onChange: (fields: FeedbackFields) => void;
  onSubmit: (event: React.FormEvent) => void;
}) {
  return (
    <form onSubmit={(event) => void onSubmit(event)} className="space-y-5" noValidate>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">Score (optional)</legend>
        <div className="flex flex-wrap gap-2">
          {[1, 2, 3, 4, 5].map((score) => {
            const on = fields.rating === score;
            return (
              <button
                key={score}
                type="button"
                aria-pressed={on}
                aria-label={`${score} out of 5`}
                className={`grid h-11 w-11 place-items-center rounded-full border text-sm ${on ? "border-accent bg-accent-strong text-white" : "border-line"}`}
                onClick={() => onChange({ ...fields, rating: on ? null : score })}
              >
                {score}
              </button>
            );
          })}
        </div>
      </fieldset>
      <label className={LABEL}>
        Category (optional)
        <select
          className={FIELD}
          value={fields.category}
          onChange={(event) => onChange({ ...fields, category: event.target.value as FeedbackFields["category"] })}
        >
          {FEEDBACK_CATEGORIES.map((item) => (
            <option key={item.value} value={item.value}>
              {item.label}
            </option>
          ))}
        </select>
      </label>
      <label className={LABEL}>
        Your thoughts
        <textarea
          className={`${FIELD} min-h-36 py-2`}
          value={fields.message}
          maxLength={2000}
          onChange={(event) => onChange({ ...fields, message: event.target.value })}
          placeholder="What worked, what did not, or what you wish this desk could do."
        />
      </label>
      {error ? (
        <p className="text-sm text-muted" role="alert">
          {error}
        </p>
      ) : null}
      <Button type="submit" disabled={pending}>
        {pending ? "Sending…" : "Send"}
      </Button>
    </form>
  );
}

function FeedbackList({ rows, error, companyView }: { rows: FeedbackRow[] | null; error: string; companyView: boolean }) {
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-medium">{companyView ? "Notes from this company" : "Your earlier notes"}</h2>
      {error ? (
        <p className="text-sm text-muted" role="alert">
          {error}
        </p>
      ) : null}
      {rows?.length === 0 ? <p className="text-sm text-muted">Nothing sent yet.</p> : null}
      <ul className="space-y-3">
        {(rows ?? []).map((row) => (
          <li key={row.id} className="glass-card space-y-1 rounded-2xl border border-line p-4">
            <p className="text-xs text-muted">
              {companyView && row.author_name ? `${row.author_name} · ` : ""}
              {categoryLabel(row.category)}
              {row.rating ? ` · ${row.rating} / 5` : ""}
            </p>
            <p className="text-sm whitespace-pre-wrap">{row.message}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
