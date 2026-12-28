import type { ChatFile } from "../types";

/** Mirrors the server: photos and documents 10 MB, videos 25 MB, up to five files on a message. The server checks the real file type. */
export const MAX_FILES = 5;
export const ACCEPT =
  "image/jpeg,image/png,image/webp,image/gif,video/mp4,video/quicktime,video/webm,application/pdf,.docx,.txt,.md,.csv,.pdf";
const MB = 1024 * 1024;

export type PendingFile = {
  key: string;
  name: string;
  size: number;
  kind: ChatFile["kind"];
  status: "uploading" | "ready" | "failed";
  file?: ChatFile;
  error?: string;
};

export function kindOf(file: { type: string; name: string }): ChatFile["kind"] {
  if (file.type.startsWith("image/")) return "image";
  if (file.type.startsWith("video/")) return "video";
  return "document";
}

export function limitFor(kind: ChatFile["kind"]): number {
  return kind === "video" ? 25 * MB : 10 * MB;
}

/** A plain reason when a picked file can be refused before it is uploaded. */
export function refusal(file: { type: string; name: string; size: number }, already: number): string {
  if (already >= MAX_FILES) return `Attach up to ${MAX_FILES} files at a time.`;
  if (file.size === 0) return "That file is empty.";
  const kind = kindOf(file);
  if (file.size > limitFor(kind))
    return `${kind === "video" ? "Videos" : kind === "image" ? "Photos" : "Documents"} can be ${limitFor(kind) / MB} MB or smaller.`;
  return "";
}

export function sizeLabel(bytes: number): string {
  if (bytes >= MB) return `${(bytes / MB).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

/** What an owner line says when only files were sent. The server uses the same words. */
export function defaultText(names: string[]): string {
  return names.length > 0 ? `Attached ${names.slice(0, MAX_FILES).join(", ")}` : "";
}
