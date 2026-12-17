/**
 * The iPhone app is a thin native shell around this web app. The shell injects `window.Capacitor`, so the web code
 * talks to it through that object and ships no native code of its own. In a normal browser everything here is off.
 */

type PushToken = { value: string };
type PushTap = { notification: { data?: { href?: unknown } } };
type Handle = { remove: () => Promise<void> };

export type PushPlugin = {
  checkPermissions: () => Promise<{ receive: string }>;
  requestPermissions: () => Promise<{ receive: string }>;
  register: () => Promise<void>;
  addListener(name: "registration", fn: (token: PushToken) => void): Promise<Handle>;
  addListener(name: "registrationError", fn: (error: unknown) => void): Promise<Handle>;
  addListener(name: "pushNotificationActionPerformed", fn: (tap: PushTap) => void): Promise<Handle>;
};

type CapacitorGlobal = { isNativePlatform?: () => boolean; getPlatform?: () => string; Plugins?: { PushNotifications?: PushPlugin } };

function shell(): CapacitorGlobal | undefined {
  if (typeof window === "undefined") return undefined;
  return (window as unknown as { Capacitor?: CapacitorGlobal }).Capacitor;
}

export function isNativeApp(): boolean {
  return shell()?.isNativePlatform?.() === true;
}

export function pushPlugin(): PushPlugin | null {
  return isNativeApp() ? (shell()?.Plugins?.PushNotifications ?? null) : null;
}

/** Only places inside this app. A notification must never send someone to another site. */
export function safeHref(value: unknown): string | null {
  if (typeof value !== "string") return null;
  if (!value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return null;
  return value;
}

export function hrefFromTap(tap: PushTap): string | null {
  return safeHref(tap.notification?.data?.href);
}

export const TOKEN_KEY = "nc-push-token";
