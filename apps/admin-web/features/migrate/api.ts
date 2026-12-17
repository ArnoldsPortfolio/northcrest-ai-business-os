import type { Check, Target } from "./wizard";
import { mappingToSend } from "./wizard";

export type Sheet = {
  index: number;
  name: string;
  headers: string[];
  row_count: number;
  target: Target;
  mapping: Record<string, string>;
  unmapped: string[];
};

export type PastImport = {
  id: string;
  target: Target;
  status: string;
  row_count: number;
  updated_at: string;
  leads: number;
  visits: number;
  can_undo: boolean;
};

async function read<T>(response: Response): Promise<T> {
  const text = await response.text();
  if (!response.ok) throw new Error(text || response.statusText);
  return JSON.parse(text) as T;
}

export async function detect(file: File): Promise<{ filename: string; sheets: Sheet[] }> {
  const body = new FormData();
  body.set("file", file);
  return read(await fetch("/api/backend/v1/imports/detect", { method: "POST", body }));
}

export async function check(file: File, sheet: number, target: Target, mapping: Record<string, string> | null): Promise<Check> {
  const body = new FormData();
  body.set("file", file);
  body.set("target", target);
  body.set("sheet", String(sheet));
  // null lets the server suggest the columns for this kind of data
  body.set("mapping", mapping === null ? "{}" : JSON.stringify(mappingToSend(mapping)));
  return read(await fetch("/api/backend/v1/imports/dry-run", { method: "POST", body }));
}

export async function commit(batchId: string): Promise<{ imported: number; replayed: boolean }> {
  const response = await fetch("/api/backend/v1/imports/commit", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ batch_id: batchId }),
  });
  return read(response);
}

export async function undo(batchId: string): Promise<{ leads: number; visits: number; people: number }> {
  const response = await fetch("/api/backend/v1/imports/undo", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ batch_id: batchId }),
  });
  return read(response);
}

export async function history(): Promise<{ items: PastImport[]; undo_days: number }> {
  return read(await fetch("/api/backend/v1/imports/history", { cache: "no-store" }));
}
