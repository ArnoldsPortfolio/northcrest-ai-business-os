import { demoResponse } from "./demo-data";

const DEMO = process.env.NEXT_PUBLIC_DESK_ADAPTER === "mock";

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  if (DEMO) {
    const fixture = demoResponse(path, init);
    if (fixture !== undefined) return structuredClone(fixture) as T;
  }
  const response = await fetch(`/api/backend/${path}`, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers || {}) },
    cache: "no-store",
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || response.statusText);
  }
  return response.json() as Promise<T>;
}

/** Multipart upload. The browser sets the boundary, so this does not force a JSON content type. */
export async function apiForm<T>(path: string, body: FormData, method: "PUT" | "POST" = "PUT"): Promise<T> {
  if (DEMO && path.split("?")[0] === "/v1/account/avatar") {
    return { avatar_url: "/v1/account/avatar?v=1" } as T;
  }
  const response = await fetch(`/api/backend/${path}`, { method, body, cache: "no-store" });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || response.statusText);
  }
  return response.json() as Promise<T>;
}
