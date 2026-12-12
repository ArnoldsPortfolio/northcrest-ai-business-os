export type ActivityStatus = "ok" | "attention" | "error";

/** Backend rows use "ok" and "attention". Anything that reads as a failure is an error. */
export function toActivityStatus(raw: string): ActivityStatus {
  const value = raw.toLowerCase();
  if (value === "ok" || value === "healthy") return "ok";
  if (["error", "failed", "failure", "dead_letter"].includes(value)) return "error";
  return "attention";
}
