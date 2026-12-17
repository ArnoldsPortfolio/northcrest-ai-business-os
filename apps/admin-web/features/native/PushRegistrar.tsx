"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { pushPlugin } from "./bridge";
import { listen } from "./push";

/**
 * In the iPhone app: open the right screen when a notification is tapped, and quietly refresh this phone's token each launch
 * if the person already allowed notifications. It never shows the permission prompt itself; Settings does that when asked.
 */
export function PushRegistrar() {
  const router = useRouter();
  useEffect(() => {
    const plugin = pushPlugin();
    if (!plugin) return undefined;
    let stop: (() => void) | undefined;
    let cancelled = false;
    listen(plugin, (href) => router.push(href)).then((remove) => {
      if (cancelled) remove();
      else stop = remove;
    });
    plugin
      .checkPermissions()
      .then((state) => (state.receive === "granted" ? plugin.register() : undefined))
      .catch(() => undefined);
    return () => {
      cancelled = true;
      stop?.();
    };
  }, [router]);
  return null;
}
