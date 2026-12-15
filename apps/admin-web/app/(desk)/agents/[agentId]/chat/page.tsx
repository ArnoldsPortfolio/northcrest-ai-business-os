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

  useEffect(() => {
    if (agentId === "personal-assistant") router.replace("/");
    if (hidden) router.replace("/agents");
  }, [agentId, hidden, router]);

  if (!agentId || agentId === "personal-assistant" || hidden) return null;
  return <AgentChat agentKey={agentId} />;
}
