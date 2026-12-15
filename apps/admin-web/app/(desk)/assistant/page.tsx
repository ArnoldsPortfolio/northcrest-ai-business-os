"use client";

import { DeskChat } from "@/features/assistant-voice/DeskChat";
import { useVoiceHost } from "@/features/assistant-voice/voice-host";

export default function AssistantPage() {
  const voice = useVoiceHost();
  return <DeskChat onMic={voice.openVoice} />;
}
