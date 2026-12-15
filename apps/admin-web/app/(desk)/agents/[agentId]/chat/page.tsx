"use client";

import { AgentChat } from "@/features/agents-hub/AgentChat";
import { useParams, useRouter } from "next/navigation";
import { useEffect } from "react";

export default function AgentChatPage() {
  const params = useParams<{ agentId: string }>();
  const router = useRouter();
  const agentId = decodeURIComponent(params.agentId || "");

  useEffect(() => {
    if (agentId === "personal-assistant") router.replace("/");
  }, [agentId, router]);

  if (!agentId || agentId === "personal-assistant") return null;
  return <AgentChat agentKey={agentId} />;
}
