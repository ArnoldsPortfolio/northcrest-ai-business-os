"use client";

import { api } from "@/lib/api";
import { useResource } from "@/lib/use-resource";
import { useState } from "react";
import { isNativeApp, pushPlugin } from "./bridge";
import { turnOn } from "./push";

type Status = { provider: string; live: boolean; devices: number; note: string };

const button = "rounded-full border border-ink/15 px-4 py-2 text-sm text-ink hover:bg-ink/5 disabled:opacity-50";

/** Settings card for phone notifications. Only the iPhone app can turn them on; the browser can still send a test to a signed-in phone. */
export function PhoneNotifications() {
  const status = useResource<Status>(() => api("/v1/devices/status"), "devices");
  const [note, setNote] = useState("");
  const native = isNativeApp();

  async function enable() {
    const plugin = pushPlugin();
    if (!plugin) return;
    setNote(
      (await turnOn(plugin))
        ? "Notifications are on for this phone."
        : "Notifications are off. You can allow them in the iPhone Settings app.",
    );
    setTimeout(status.reload, 1500);
  }

  async function test() {
    try {
      const result = await api<{ sent: number }>("/v1/devices/test", { method: "POST" });
      setNote(result.sent > 0 ? "Test sent. It should arrive in a moment." : "No phone is signed in for notifications yet.");
    } catch {
      setNote("The test could not be sent.");
    }
  }

  return (
    <section aria-label="Phone notifications" className="glass-tile space-y-3 rounded-3xl p-5">
      <h2 className="text-base font-medium text-ink">Phone notifications</h2>
      <p className="text-sm text-muted">
        Get a ping on your iPhone for new leads and texts. The message never shows the person's name or number.
      </p>
      {status.data ? (
        <p className="text-sm text-ink">
          {status.data.devices} {status.data.devices === 1 ? "phone" : "phones"} signed in. {status.data.note}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {native ? (
          <button type="button" className={button} onClick={enable}>
            Turn on for this phone
          </button>
        ) : (
          <p className="text-sm text-muted">Open the North Crest iPhone app to turn this on.</p>
        )}
        <button type="button" className={button} onClick={test}>
          Send a test
        </button>
      </div>
      {note ? <output className="block text-sm text-ink">{note}</output> : null}
    </section>
  );
}
