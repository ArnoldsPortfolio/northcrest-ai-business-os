import { errorText } from "./wizard";

export type Connection = { provider: string; name: string; configured: boolean; connected: boolean };

async function read<T>(response: Response): Promise<T> {
  const text = await response.text();
  if (!response.ok) throw new Error(text || response.statusText);
  return JSON.parse(text) as T;
}

export async function connections(): Promise<Connection[]> {
  return (await read<{ items: Connection[] }>(await fetch("/api/backend/v1/connections", { cache: "no-store" }))).items;
}

/** Sends the person to HubSpot to sign in and approve read access to contacts. */
export async function startHubspot(): Promise<void> {
  const result = await read<{ url: string }>(await fetch("/api/backend/v1/connections/hubspot/start", { method: "POST" }));
  window.location.assign(result.url);
}

/** The connected account's contacts as a CSV file, so they go through the same checks as an upload. */
export async function pullHubspot(): Promise<File> {
  const response = await fetch("/api/backend/v1/connections/hubspot/export", { cache: "no-store" });
  if (!response.ok) throw new Error(errorText(new Error(await response.text())));
  return new File([await response.blob()], "hubspot-contacts.csv", { type: "text/csv" });
}

export async function disconnectHubspot(): Promise<void> {
  await read(await fetch("/api/backend/v1/connections/hubspot/disconnect", { method: "POST" }));
}
