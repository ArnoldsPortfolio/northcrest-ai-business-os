import { Badge } from "@/components/ui/badge";
import type { AssistantStatus } from "../types";

export function ModeBadge({ status }: { status: AssistantStatus | null }) {
  if (!status) return null;
  if (status.mode === "mock") {
    return <Badge tone="warn">Mock mode</Badge>;
  }
  return <Badge tone="good">{status.model}</Badge>;
}
