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

/** Providers whose people can be pulled straight into the import checks. */
export const PULLABLE = ["hubspot", "salesforce", "jobber"];

/** Sends the person to the provider's sign-in page to approve read access. */
export async function startConnect(provider: string): Promise<void> {
  const result = await read<{ url: string }>(await fetch(`/api/backend/v1/connections/${provider}/start`, { method: "POST" }));
  window.location.assign(result.url);
}

/** The connected account's people as a CSV file, so they go through the same checks as an upload. */
export async function pullExport(provider: string): Promise<File> {
  const response = await fetch(`/api/backend/v1/connections/${provider}/export`, { cache: "no-store" });
  if (!response.ok) throw new Error(errorText(new Error(await response.text())));
  return new File([await response.blob()], `${provider}-contacts.csv`, { type: "text/csv" });
}

export async function disconnectProvider(provider: string): Promise<void> {
  await read(await fetch(`/api/backend/v1/connections/${provider}/disconnect`, { method: "POST" }));
}
