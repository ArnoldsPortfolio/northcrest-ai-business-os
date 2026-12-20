"use client";

import { useSession } from "@/features/shell/session-context";
import { usePorts } from "@/lib/ports";
import { usePathname } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { canUseAssistant } from "./access";
import { ListenGesturePrompt } from "./components/ListenGesturePrompt";
import { useAssistantThread } from "./hooks/use-assistant-thread";
import { useReplySpeaker } from "./hooks/use-reply-speaker";
import { callNote } from "./listen/call-note";
import { ListenSession } from "./listen/listen-session";
import { AnalyserMicMeter } from "./listen/mic-meter";
import { type ListenPhase, isListenShortcut } from "./listen/opening";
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
  /** Start or end a voice conversation (the call). */
  toggleListen: () => void;
  /** Start or stop dictating into the message box. */
  toggleDictate: () => void;
  mode: "off" | "dictate" | "call";
  allowListen: () => void;
  readBars: () => number[];
  readLevel: () => number;
  /** Agent call: what the assistant is doing while the microphone stays open. */
  callStatus: "listening" | "thinking" | "speaking";
  /** The line under the mic strip: how sending works, and why the voice is not Hailey's when it is not. */
  voiceNote: string | undefined;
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
  const [panelOpen, setPanelOpen] = useState(false);
  const [phase, setPhase] = useState<ListenPhase>("off");
  const [mode, setMode] = useState<"off" | "dictate" | "call">("off");
  const modeRef = useRef<"off" | "dictate" | "call">("off");
  const draftRef = useRef("");
  draftRef.current = thread.draft;
  const setDraftRef = useRef(thread.setDraft);
  setDraftRef.current = thread.setDraft;
  const [notice, setNotice] = useState("");
  const [reducedMotion, setReducedMotion] = useState(false);
  const phaseRef = useRef<ListenPhase>("off");
  phaseRef.current = phase;
  const listenRef = useRef<ListenSession | null>(null);
  if (listenRef.current === null) {
    listenRef.current = new ListenSession(
      new AnalyserMicMeter(),
      new BrowserSpeechInput(),
      (text) => {
        // Dictation and calls both fill the message box. Nothing is sent, and the assistant does nothing, until you press Send.
        setDraftRef.current(`${draftRef.current} ${text}`.trim());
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

  const prime = speaker.prime;
  const choose = useCallback((next: "off" | "dictate" | "call") => {
    modeRef.current = next;
    setMode(next);
  }, []);
  const toggleMode = useCallback(
    (wanted: "dictate" | "call") => {
      prime();
      const live = listenRef.current;
      if (!live) return;
      if (phaseRef.current === "listening" && modeRef.current !== wanted) {
        // Already listening in the other way: switch without closing the microphone.
        choose(wanted);
        return;
      }
      void live.toggle().then((next) => {
        applyPhase(next);
        choose(next === "listening" ? wanted : "off");
      });
    },
    [applyPhase, choose, prime],
  );
  const toggleListen = useCallback(() => toggleMode("call"), [toggleMode]);
  const toggleDictate = useCallback(() => toggleMode("dictate"), [toggleMode]);

  const allowListen = useCallback(() => {
    prime();
    void listenRef.current?.start().then((next) => {
      applyPhase(next);
      choose(next === "listening" ? "call" : "off");
    });
  }, [applyPhase, choose, prime]);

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
    choose("off");
  }, [deskOwnsVoice, choose]);

  useEffect(() => {
    if (phase !== "listening" && modeRef.current !== "off") choose("off");
  }, [phase, choose]);

  const setSpoken = speaker.setActive;
  useEffect(() => {
    // Replies are read aloud only during a voice conversation, not while dictating.
    setSpoken(phase === "listening" && mode === "call");
  }, [phase, mode, setSpoken]);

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
    toggleDictate,
    mode,
    allowListen,
    readBars,
    readLevel,
    voiceNote: callNote(mode, speaker.engine, speaker.problem),
    callStatus: speaker.speaking ? "speaking" : thread.sending ? "thinking" : "listening",
  };

  return (
    <AssistantRuntimeContext.Provider value={value}>
      {children}
      {allowed && phase === "needs-gesture" ? <ListenGesturePrompt onAllow={allowListen} /> : null}
    </AssistantRuntimeContext.Provider>
  );
}
