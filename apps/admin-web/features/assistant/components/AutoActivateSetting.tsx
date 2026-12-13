"use client";

import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { useEffect, useState } from "react";
import { canUseAssistant } from "../access";

export function AutoActivateSetting() {
  const { listenPreference } = usePorts();
  const { session } = useSession();
  const allowed = canUseAssistant(session.role);
  const [enabled, setEnabled] = useState(false);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!allowed) return;
    let cancelled = false;
    listenPreference
      .read()
      .then((value) => {
        if (cancelled) return;
        setEnabled(value);
        setReady(true);
      })
      .catch(() => {
        if (!cancelled) setError("The listen setting could not be loaded.");
      });
    return () => {
      cancelled = true;
    };
  }, [allowed, listenPreference]);

  if (!allowed) return null;

  async function change(next: boolean) {
    const previous = enabled;
    setEnabled(next);
    setError("");
    try {
      setEnabled(await listenPreference.save(next));
    } catch (reason) {
      setEnabled(previous);
      setError(reason instanceof Error ? reason.message : "The listen setting was not saved.");
    }
  }

  return (
    <fieldset className="rounded-2xl border border-line p-4">
      <legend className="px-1 text-sm font-medium">Personal Assistant Agent</legend>
      <label className="mt-2 flex items-start gap-3 text-sm">
        <input
          type="checkbox"
          className="mt-1"
          checked={enabled}
          disabled={!ready}
          onChange={(event) => void change(event.target.checked)}
        />
        <span>
          <span className="font-medium">Auto-activate assistant when the app opens</span>
          <span className="mt-1 block text-muted">
            Off by default. When on, the assistant starts listening after you open the desk. If the browser blocks the microphone, one tap
            allows it.
          </span>
        </span>
      </label>
      {error ? <p className="mt-2 text-xs text-muted">{error}</p> : null}
    </fieldset>
  );
}
