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
import { type ListenPhase, isListenShortcut, openingShouldListen } from "./listen/opening";
import { BrowserSpeechInput } from "./listen/speech-input";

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
  const { assistant, voice, listenPreference } = usePorts();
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
  if (listenRef.current === null) {
    listenRef.current = new ListenSession(
      new AnalyserMicMeter(),
      new BrowserSpeechInput(),
      (text) => {
        void sendVoiceRef.current(text);
        setPanelOpen(true);
      },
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

  const toggleListen = useCallback(() => {
    void listenRef.current?.toggle().then(applyPhase);
  }, [applyPhase]);

  const allowListen = useCallback(() => {
    void listenRef.current?.start().then(applyPhase);
  }, [applyPhase]);

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const apply = () => setReducedMotion(media.matches);
    apply();
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, []);

  useEffect(() => {
    if (!deskOwnsVoice) return;
    listenRef.current?.stop();
    setPhase("off");
  }, [deskOwnsVoice]);

  useEffect(() => {
    if (!allowed || deskOwnsVoice) return;
    let cancelled = false;
    listenPreference
      .read()
      .then(async (autoActivate) => {
        if (cancelled || !openingShouldListen(autoActivate, "off")) return;
        const next = await listenRef.current?.start();
        if (cancelled) {
          listenRef.current?.stop();
          return;
        }
        if (next) applyPhase(next);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [allowed, applyPhase, deskOwnsVoice, listenPreference]);

  useEffect(() => {
    const active = listenRef.current;
    if (!active || phase !== "listening") return;
    if (speaker.speaking) active.pauseRecognition();
    else active.resumeRecognition();
  }, [phase, speaker.speaking]);

  useEffect(() => {
    return () => {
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
  };

  return (
    <AssistantRuntimeContext.Provider value={value}>
      {children}
      {allowed && phase === "needs-gesture" ? <ListenGesturePrompt onAllow={allowListen} /> : null}
    </AssistantRuntimeContext.Provider>
  );
}
