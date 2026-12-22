/** A personal profile photo. Company logos are not accepted here. */

export const AVATAR_MAX_BYTES = 5 * 1024 * 1024;

const TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const OWN = "/v1/account/avatar";
const MEMBER = /^\/v1\/team\/members\/[0-9a-fA-F-]{32,36}\/avatar$/;

export function avatarFileProblem(file: { type: string; size: number } | null): string {
  if (!file || file.size <= 0) return "Choose a JPEG, PNG, or WebP image.";
  if (!TYPES.has(kind(file.type))) return "Use a JPEG, PNG, or WebP image.";
  if (file.size > AVATAR_MAX_BYTES) return "Profile photos need to be 5 MB or smaller.";
  return "";
}

/** The server answers with {"detail": "..."}. Show only that sentence. */
export function avatarProblemText(raw: string): string {
  try {
    const parsed = JSON.parse(raw) as { detail?: unknown };
    if (typeof parsed.detail === "string" && parsed.detail) return parsed.detail;
  } catch {
    // not JSON
  }
  return "That photo could not be saved.";
}

/** Desk path for a photo URL the API returned. Anything else stays blank so the initials show. */
export function deskAvatarSrc(avatarUrl: string | null | undefined): string {
  if (!avatarUrl || avatarUrl.includes("://") || avatarUrl.includes("..")) return "";
  const path = avatarUrl.split("?", 1)[0];
  if (path !== OWN && !MEMBER.test(path)) return "";
  return `/api/backend${avatarUrl}`;
}

export function initialsFromName(name: string): string {
  const letters = name
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
  return letters.slice(0, 2) || "?";
}

function kind(type: string): string {
  const raw = type.split(";", 1)[0].trim().toLowerCase();
  if (raw === "image/jpg" || raw === "image/pjpeg") return "image/jpeg";
  return raw;
}
