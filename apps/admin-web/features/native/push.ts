import { api } from "@/lib/api";
import { type PushPlugin, TOKEN_KEY, hrefFromTap } from "./bridge";

/** Tell the server this phone wants notifications, and remember the token so sign-out can remove it. */
export async function saveToken(token: string): Promise<void> {
  await api("/v1/devices", { method: "POST", body: JSON.stringify({ token, platform: "ios" }) });
  window.localStorage.setItem(TOKEN_KEY, token);
}

export async function forgetToken(): Promise<void> {
  const token = window.localStorage.getItem(TOKEN_KEY);
  if (!token) return;
  window.localStorage.removeItem(TOKEN_KEY);
  try {
    await api("/v1/devices/remove", { method: "POST", body: JSON.stringify({ token }) });
  } catch {
    // Signing out must not fail because the phone could not be forgotten.
  }
}

/** Listen for the phone's token and for taps on a notification. Returns a function that stops listening. */
export async function listen(plugin: PushPlugin, open: (href: string) => void): Promise<() => void> {
  const registration = await plugin.addListener("registration", (token) => {
    saveToken(token.value).catch(() => undefined);
  });
  const tapped = await plugin.addListener("pushNotificationActionPerformed", (tap) => {
    const href = hrefFromTap(tap);
    if (href) open(href);
  });
  return () => {
    registration.remove();
    tapped.remove();
  };
}

/** Ask permission (only when a person asks) and register. Returns whether notifications are now allowed. */
export async function turnOn(plugin: PushPlugin): Promise<boolean> {
  const state = await plugin.requestPermissions();
  if (state.receive !== "granted") return false;
  await plugin.register();
  return true;
}
