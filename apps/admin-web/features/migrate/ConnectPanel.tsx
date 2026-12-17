"use client";

import { useEffect, useState } from "react";
import { type Connection, connections, disconnectHubspot, pullHubspot, startHubspot } from "./connect";
import { errorText } from "./wizard";

const button = "rounded-full border border-ink/15 px-4 py-2 text-sm text-ink hover:bg-ink/5 disabled:opacity-50";

/** One-click HubSpot: connect once, then pull contacts straight into the checks. */
export function ConnectPanel({ onFile }: { onFile: (file: File) => void }) {
  const [state, setState] = useState<Connection | null | "none">(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");

  useEffect(() => {
    connections()
      .then((list) => setState(list.find((item) => item.provider === "hubspot") ?? "none"))
      .catch(() => setState("none"));
  }, []);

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

  if (state === null) return <p className="text-sm text-muted">Checking HubSpot…</p>;
  if (state === "none" || !state.configured)
    return (
      <p className="rounded-2xl border border-line p-4 text-sm text-muted">
        One-click HubSpot is not set up for this app yet. Export your contacts as a file and drop it in below.
      </p>
    );
  return (
    <div className="space-y-2 rounded-2xl border border-line p-4 text-sm">
      {state.connected ? (
        <>
          <p className="text-ink">HubSpot is connected.</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={button} disabled={busy} onClick={() => run(async () => onFile(await pullHubspot()))}>
              {busy ? "Pulling…" : "Pull my contacts from HubSpot"}
            </button>
            <button
              type="button"
              className="text-xs text-muted underline"
              onClick={() =>
                run(async () => {
                  await disconnectHubspot();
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
          <p className="text-muted">Sign in to HubSpot once. We only ask to read your contacts.</p>
          <button type="button" className={button} disabled={busy} onClick={() => run(startHubspot)}>
            Connect HubSpot
          </button>
        </>
      )}
      {note ? <output className="block text-ink">{note}</output> : null}
    </div>
  );
}
