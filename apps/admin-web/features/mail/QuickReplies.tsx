"use client";

import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { type Template, type Thread, fillTemplate } from "./mail";

type Props = { thread: Thread; myName: string; draft: string; onInsert: (text: string) => void; onNotice: (message: string) => void };

/** Reusable replies. Inserting one only fills the box. Nothing is sent until the person saves the reply. */
export function QuickReplies({ thread, myName, draft, onInsert, onNotice }: Props) {
  const [templates, setTemplates] = useState<Template[]>([]);
  const [name, setName] = useState("");

  const load = useCallback(() => {
    api<{ templates: Template[] }>("/v1/mail/templates")
      .then((body) => setTemplates(body.templates))
      .catch(() => setTemplates([]));
  }, []);
  useEffect(load, [load]);

  async function save() {
    try {
      const body = await api<{ templates: Template[] }>("/v1/mail/templates", {
        method: "POST",
        body: JSON.stringify({ name, body: draft }),
      });
      setTemplates(body.templates);
      setName("");
      onNotice("Saved as a quick reply");
    } catch {
      onNotice("That quick reply could not be saved.");
    }
  }

  async function remove(id: string) {
    const body = await api<{ templates: Template[] }>(`/v1/mail/templates/${id}`, { method: "DELETE" });
    setTemplates(body.templates);
    onNotice("Quick reply deleted");
  }

  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <select
          aria-label="Insert quick reply"
          className="rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
          value=""
          onChange={(event) => {
            const found = templates.find((item) => item.id === event.target.value);
            if (found) onInsert(fillTemplate(found.body, thread, myName));
          }}
        >
          <option value="">Quick replies…</option>
          {templates.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
        {thread.reply_draft ? (
          <Button type="button" size="sm" variant="outline" onClick={() => onInsert(thread.reply_draft ?? "")}>
            Suggest a reply
          </Button>
        ) : null}
      </div>
      <details className="text-sm">
        <summary className="cursor-pointer">Manage quick replies</summary>
        <div className="mt-1 space-y-1">
          <p className="text-xs text-muted">
            Use {"{{first_name}}"}, {"{{subject}}"}, {"{{my_name}}"} and {"{{account}}"} to fill in details.
          </p>
          <ul>
            {templates.map((item) => (
              <li key={item.id} className="flex items-center justify-between gap-2">
                <span>{item.name}</span>
                <Button type="button" size="icon" variant="ghost" aria-label={`Delete ${item.name}`} onClick={() => remove(item.id)}>
                  <Trash2 size={14} aria-hidden />
                </Button>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center gap-2">
            <input
              aria-label="Quick reply name"
              className="rounded-xl border border-line bg-transparent px-2 py-1 text-sm"
              placeholder="Name for the reply in the box"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <Button type="button" size="sm" variant="outline" disabled={!name.trim() || !draft.trim()} onClick={save}>
              Save the reply as a quick reply
            </Button>
          </div>
        </div>
      </details>
    </div>
  );
}
