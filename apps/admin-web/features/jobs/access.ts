/** Job status words a technician can set. The server checks the assignment. */

export const JOB_STATUS_CHOICES = [
  { id: "en_route", label: "On the way" },
  { id: "arrived", label: "Arrived" },
  { id: "completed", label: "Finished" },
] as const;

export function canUpdateJobStatus(role: string): boolean {
  return role === "owner" || role === "admin" || role === "dispatcher" || role === "technician";
}
