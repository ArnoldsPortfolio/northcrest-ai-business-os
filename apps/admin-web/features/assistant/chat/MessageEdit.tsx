"use client";

import { Pencil } from "lucide-react";
import { useState } from "react";

const BUTTON =
  "inline-flex h-8 items-center gap-1.5 rounded-full px-2.5 text-xs text-muted transition-colors hover:bg-ink/10 hover:text-ink focus-visible:bg-ink/10 disabled:opacity-40 motion-reduce:transition-none";

/** Edit a sent line. Saving replaces it, and the answers after it, with a fresh answer. */
export function MessageEdit({ body, busy, onSave }: { body: string; busy: boolean; onSave: (text: string) => void }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState(body);
  if (!open) {
    return (
      <div className="mt-1 flex justify-end md:opacity-0 md:transition-opacity md:group-focus-within:opacity-100 md:group-hover:opacity-100">
        <button
          type="button"
          className={BUTTON}
          disabled={busy}
          onClick={() => {
            setText(body);
            setOpen(true);
          }}
        >
          <Pencil size={13} aria-hidden /> Edit
        </button>
      </div>
    );
  }
  const changed = text.trim() !== "" && text.trim() !== body.trim();
  return (
    <form
      className="mt-2 ml-auto max-w-[40rem] space-y-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (!changed) return;
        setOpen(false);
        onSave(text.trim());
      }}
    >
      <textarea
        aria-label="Edit your message"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Escape") setOpen(false);
        }}
        rows={3}
        // biome-ignore lint/a11y/noAutofocus: the owner just asked to edit this line
        autoFocus
        className="w-full resize-y rounded-2xl border border-ink/20 bg-paper/60 px-3 py-2 text-base text-ink outline-none focus-visible:ring-2 focus-visible:ring-ink/30"
      />
      <div className="flex justify-end gap-2">
        <button type="button" className={BUTTON} onClick={() => setOpen(false)}>
          Cancel
        </button>
        <button
          type="submit"
          disabled={!changed || busy}
          className="inline-flex h-8 items-center rounded-full bg-accent-strong px-3 text-xs text-white disabled:opacity-40"
        >
          Save and resend
        </button>
      </div>
    </form>
  );
}
