"use client";

import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { canUseAssistant } from "./access";
import { ListenGesturePrompt } from "./components/ListenGesturePrompt";
import { useAssistantThread } from "./hooks/use-assistant-thread";
import { useReplySpeaker } from "./hooks/use-reply-speaker";
import { ListenSession } from "./listen/listen-session";
import { AnalyserMicMeter } from "./listen/mic-meter";
import { type ListenPhase, isListenShortcut } from "./listen/opening";
import { BrowserSpeechInput } from "./listen/speech-input";
import { UtteranceBuffer } from "./listen/utterance-buffer";

type ThreadState = ReturnType<typeof useAssistantThread>;
type SpeakerState = ReturnType<typeof useReplySpeaker>;

export type AssistantRuntimeValue = {
  allowed: boolean;
  thread: ThreadState;
  speaker: SpeakerState;
  phase: ListenPhase;
  notice: string;
  reducedMotion: boolean;
  panelOpen: boolean;
  setPanelOpen: (open: boolean) => void;
  toggleListen: () => void;
  allowListen: () => void;
  readBars: () => number[];
  readLevel: () => number;
  /** Agent call: what the assistant is doing while the microphone stays open. */
  callStatus: "listening" | "thinking" | "speaking";
};

const AssistantRuntimeContext = createContext<AssistantRuntimeValue | null>(null);

export function useAssistantRuntime(): AssistantRuntimeValue {
  const value = useContext(AssistantRuntimeContext);
  if (!value) throw new Error("useAssistantRuntime must be used inside AssistantRuntime");
  return value;
}

export function listenControls(runtime: AssistantRuntimeValue) {
  return {
    phase: runtime.phase,
    speaking: runtime.speaker.speaking,
    notice: runtime.notice,
    reducedMotion: runtime.reducedMotion,
    onToggle: runtime.toggleListen,
    readBars: runtime.readBars,
    readLevel: runtime.readLevel,
  };
}

export function AssistantRuntime({ children }: { children: React.ReactNode }) {
  const { assistant, voice } = usePorts();
  const pathname = usePathname();
  const deskOwnsVoice = pathname === "/" || pathname === "/assistant" || pathname.startsWith("/agents");
  const { session } = useSession();
  const allowed = canUseAssistant(session.role);
  const speaker = useReplySpeaker(voice);
  const thread = useAssistantThread(assistant, allowed, speaker.playback);
  const sendVoiceRef = useRef(thread.sendVoice);
  sendVoiceRef.current = thread.sendVoice;
  const [panelOpen, setPanelOpen] = useState(false);
  const [phase, setPhase] = useState<ListenPhase>("off");
  const [notice, setNotice] = useState("");
  const [reducedMotion, setReducedMotion] = useState(false);
  const listenRef = useRef<ListenSession | null>(null);
  const bufferRef = useRef<UtteranceBuffer | null>(null);
  if (bufferRef.current === null) {
    // Agent call: words are held until you have been quiet for a moment, then go as one message.
    bufferRef.current = new UtteranceBuffer((text) => {
      void sendVoiceRef.current(text);
      setPanelOpen(true);
    });
  }
  if (listenRef.current === null) {
    listenRef.current = new ListenSession(
      new AnalyserMicMeter(),
      new BrowserSpeechInput(),
      (text) => bufferRef.current?.add(text),
      (next) => setPhase(next),
    );
  }

  const applyPhase = useCallback((next: ListenPhase) => {
    setPhase(next);
    if (next === "unsupported") {
      setNotice("Voice input is not available in this browser. You can still type.");
      return;
    }
    if (next === "no-device") {
      setNotice("No microphone was found. You can still type.");
      return;
    }
    setNotice("");
  }, []);

  const prime = speaker.prime;
  const toggleListen = useCallback(() => {
    prime();
    bufferRef.current?.flush();
    void listenRef.current?.toggle().then(applyPhase);
  }, [applyPhase, prime]);

  const allowListen = useCallback(() => {
    prime();
    void listenRef.current?.start().then(applyPhase);
  }, [applyPhase, prime]);

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const apply = () => setReducedMotion(media.matches);
    apply();
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, []);

  useEffect(() => {
    if (!deskOwnsVoice) return;
    bufferRef.current?.cancel();
    listenRef.current?.stop();
    setPhase("off");
  }, [deskOwnsVoice]);

  const setSpoken = speaker.setActive;
  useEffect(() => {
    setSpoken(phase === "listening");
  }, [phase, setSpoken]);

  useEffect(() => {
    const active = listenRef.current;
    if (!active || phase !== "listening") return;
    // On a call the microphone waits only while the assistant is talking, so it does not hear itself. While it thinks, you can keep talking.
    if (speaker.speaking) active.pauseRecognition();
    else active.resumeRecognition();
  }, [phase, speaker.speaking]);

  useEffect(() => {
    // Safety net: if the browser dropped the recognizer, open it again every few seconds while a call is on and the assistant is quiet.
    if (phase !== "listening" || speaker.speaking) return;
    const timer = window.setInterval(() => listenRef.current?.resumeRecognition(), 3000);
    return () => window.clearInterval(timer);
  }, [phase, speaker.speaking]);

  useEffect(() => {
    return () => {
      bufferRef.current?.cancel();
      listenRef.current?.stop();
    };
  }, []);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (!allowed) return;
      const target = event.target;
      const tag = target instanceof HTMLElement ? target.tagName : "";
      if (!isListenShortcut({ altKey: event.altKey, metaKey: event.metaKey, ctrlKey: event.ctrlKey, key: event.key, targetTag: tag }))
        return;
      event.preventDefault();
      toggleListen();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [allowed, toggleListen]);

  const readBars = useCallback(() => listenRef.current?.bars() ?? [0, 0, 0, 0, 0], []);
  const readLevel = useCallback(() => speaker.playbackLevel.current, [speaker.playbackLevel]);

  const value: AssistantRuntimeValue = {
    allowed,
    thread,
    speaker,
    phase,
    notice,
    reducedMotion,
    panelOpen,
    setPanelOpen,
    toggleListen,
    allowListen,
    readBars,
    readLevel,
    callStatus: speaker.speaking ? "speaking" : thread.sending ? "thinking" : "listening",
  };

  return (
    <AssistantRuntimeContext.Provider value={value}>
      {children}
      {allowed && phase === "needs-gesture" ? <ListenGesturePrompt onAllow={allowListen} /> : null}
    </AssistantRuntimeContext.Provider>
  );
}
