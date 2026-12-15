"use client";

import { AgentChat } from "@/features/agents-hub/AgentChat";
import { hiddenChat } from "@/features/agents-hub/chips";
import { useParams, useRouter } from "next/navigation";
import { useEffect } from "react";

export default function AgentChatPage() {
  const params = useParams<{ agentId: string }>();
  const router = useRouter();
  const agentId = decodeURIComponent(params.agentId || "");
  const hidden = hiddenChat(agentId);
  const canonical = agentId === "personal-assistant" || agentId === "assistant";

  useEffect(() => {
    if (canonical) router.replace("/");
    if (hidden) router.replace("/agents");
  }, [canonical, hidden, router]);

  if (!agentId || canonical || hidden) return null;
  return <AgentChat agentKey={agentId} />;
}
