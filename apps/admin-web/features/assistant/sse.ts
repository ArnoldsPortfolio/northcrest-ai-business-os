export type StreamEvent = {
  delta?: string;
  error?: string;
  done?: boolean;
  reply?: { id: string; role: "owner" | "assistant" | "tool"; modality: "text" | "voice"; body: string; model: string | null };
  suggestions?: unknown[];
  outbound_draft?: { channel?: string; body?: string };
  actions?: unknown[];
  owner_message_id?: string;
  activity?: { id: string; tool: string; label: string; state: "active" | "done" | "failed" };
};

export function takeEvents(buffer: string): { events: StreamEvent[]; rest: string } {
  const blocks = buffer.split("\n\n");
  const rest = blocks.pop() ?? "";
  const events: StreamEvent[] = [];
  for (const block of blocks) {
    const line = block.split("\n").find((row) => row.startsWith("data:"));
    if (!line) continue;
    events.push(JSON.parse(line.slice(5).trim()) as StreamEvent);
  }
  return { events, rest };
}
