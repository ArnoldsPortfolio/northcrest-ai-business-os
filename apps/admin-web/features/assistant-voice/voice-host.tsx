"use client";

import { type ReactNode, createContext, useContext, useState } from "react";
import { VoiceChatPanel } from "./VoiceChat";

type VoiceHostValue = { openVoice: () => void };

const VoiceHostContext = createContext<VoiceHostValue | null>(null);

export function useVoiceHost(): VoiceHostValue {
  const value = useContext(VoiceHostContext);
  if (!value) throw new Error("useVoiceHost must be used inside VoiceHost");
  return value;
}

export function VoiceHost({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <VoiceHostContext.Provider value={{ openVoice: () => setOpen(true) }}>
      {children}
      <VoiceChatPanel open={open} onClose={() => setOpen(false)} />
    </VoiceHostContext.Provider>
  );
}
