/** Words an owner sees on the workflow screens. A platform admin can still see the codes. */

const CHANNELS: Record<string, string> = {
  EmailPort: "Email",
  SmsPort: "Text message",
  TelephonyPort: "Phone",
  KnowledgePort: "Your notes",
  SchedulerPort: "The schedule",
  CrmPort: "Customer list",
  PaymentsPort: "Payments",
  NotifyPort: "A notification",
};

const KINDS: Record<string, string> = {
  start: "Start",
  action: "Step",
  decision: "Choice",
  handoff: "Hand off",
  end: "Finished",
  flow: "Job",
};

export function workflowStatus(status: string): string {
  if (status === "draft") return "Not turned on";
  if (status === "active") return "On";
  if (status === "inactive") return "Paused";
  return status;
}

export function savedLine(status: string, revision: number): string {
  return `${workflowStatus(status)} · saved version ${revision}`;
}

export function canvasHeadline(input: { editing: boolean; version: number; status: string; demo: boolean }): string {
  const mode = input.editing ? "Editing" : "Watching";
  const version = input.version ? `Version ${input.version}` : "Not saved yet";
  const practice = input.demo ? " · Practice run" : "";
  return `${mode} · ${version} · ${workflowStatus(input.status)}${practice}`;
}

export function channelLabel(port: string, technical: boolean): string {
  if (technical) return port;
  if (CHANNELS[port]) return CHANNELS[port];
  return port.replace(/Port$/, "") || "Message";
}

export function kindLabel(kind: string): string {
  return KINDS[kind] ?? "Step";
}

export function stepCaption(nodeKey: string, kind: string, technical: boolean): string {
  if (technical) return `${nodeKey} · ${kind}`;
  return kindLabel(kind);
}

export function ownerTitle(title: string, technical: boolean): string {
  if (technical) return title;
  const cleaned = title
    .replace(/\s*\(tenant\)/gi, "")
    .replace(/dead-letter/gi, "needs a person")
    .replace(/→\s*F\d+\s*/g, "")
    .replace(/\bF\d+\b/g, "")
    .replace(/\s{2,}/g, " ")
    .trim();
  return cleaned || title;
}

export function liveMark(id: string, nodeKey: string, marks: Record<string, string> | undefined): string | undefined {
  if (!marks) return undefined;
  return marks[id] ?? marks[nodeKey];
}
