"use client";

import { useEffect, useState } from "react";
import { type Connection, connections, disconnectProvider, pullExport, startConnect } from "./connect";
import { errorText } from "./wizard";

const button = "rounded-full border border-ink/15 px-4 py-2 text-sm text-ink hover:bg-ink/5 disabled:opacity-50";

/** One-click connect (HubSpot, Salesforce, Jobber): connect once, then pull people straight into the checks. */
export function ConnectPanel({ provider, name, onFile }: { provider: string; name: string; onFile: (file: File) => void }) {
  const [state, setState] = useState<Connection | null | "none">(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");

  useEffect(() => {
    connections()
      .then((list) => setState(list.find((item) => item.provider === provider) ?? "none"))
      .catch(() => setState("none"));
  }, [provider]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setNote("");
    try {
      await action();
    } catch (error) {
      setNote(errorText(error));
    }
    setBusy(false);
  }

  if (state === null) return <p className="text-sm text-muted">Checking {name}…</p>;
  if (state === "none" || !state.configured)
    return (
      <p className="rounded-2xl border border-line p-4 text-sm text-muted">
        One-click {name} is not set up for this app yet. Export your contacts as a file and drop it in below.
      </p>
    );
  return (
    <div className="space-y-2 rounded-2xl border border-line p-4 text-sm">
      {state.connected ? (
        <>
          <p className="text-ink">{name} is connected.</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={button} disabled={busy} onClick={() => run(async () => onFile(await pullExport(provider)))}>
              {busy ? "Pulling…" : "Pull my contacts from {name}"}
            </button>
            <button
              type="button"
              className="text-xs text-muted underline"
              onClick={() =>
                run(async () => {
                  await disconnectProvider(provider);
                  setState({ ...state, connected: false });
                })
              }
            >
              Disconnect
            </button>
          </div>
        </>
      ) : (
        <>
          <p className="text-muted">Sign in to {name} once. We only ask to read your contacts.</p>
          <button type="button" className={button} disabled={busy} onClick={() => run(() => startConnect(provider))}>
            Connect {name}
          </button>
        </>
      )}
      {note ? <output className="block text-ink">{note}</output> : null}
    </div>
  );
}
