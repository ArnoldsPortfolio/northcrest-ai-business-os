"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BrowserSpeech } from "../voice/browser-speech";
import type { VoicePort } from "../voice/ports";
import { ReplyPlayer } from "../voice/reply-player";
import type { ActivitySink, ReplyPlayback } from "../voice/types";
import { WebAudioClipEngine } from "../voice/web-audio-engine";

export function useReplySpeaker(voice: VoicePort) {
  const playerRef = useRef<ReplyPlayer | null>(null);
  const playbackLevel = useRef(0);
  const speakingRef = useRef(false);
  // Replies are read aloud only after the owner turns voice on with a button.
  const [enabled, setEnabled] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  // Which voice read the last reply, so the screen can say when it is not Hailey.
  const [engine, setEngine] = useState<"browser" | "elevenlabs" | null>(null);
  const [problem, setProblem] = useState("");
  const activity = useRef<ActivitySink>({
    speaking(level: number) {
      playbackLevel.current = level;
      if (speakingRef.current) return;
      speakingRef.current = true;
      setSpeaking(true);
    },
    idle() {
      playbackLevel.current = 0;
      if (!speakingRef.current) return;
      speakingRef.current = false;
      setSpeaking(false);
    },
  });

  if (playerRef.current === null) {
    playerRef.current = new ReplyPlayer(voice, new BrowserSpeech(), new WebAudioClipEngine(undefined, activity.current), activity.current);
    playerRef.current.setEnabled(false);
  }

  useEffect(() => () => playerRef.current?.stop(), []);

  const stop = useCallback(() => {
    playerRef.current?.stop();
  }, []);

  const playback = useMemo<ReplyPlayback>(
    () => ({
      onSendStart() {
        playerRef.current?.prime();
        playerRef.current?.stop();
      },
      onReply(text: string) {
        const cleaned = text.trim();
        if (!cleaned) return;
        void playerRef.current
          ?.play(cleaned)
          .then((used) => {
            if (used === "muted") return;
            setEngine(used);
            setProblem(playerRef.current?.lastProblem ?? "");
          })
          .catch(() => undefined);
      },
    }),
    [],
  );

  /** Call from a click or tap. Lets the browser play a reply later with no click. */
  const prime = useCallback(() => {
    playerRef.current?.prime();
  }, []);

  const setActive = useCallback((next: boolean) => {
    playerRef.current?.setEnabled(next);
    setEnabled(next);
  }, []);

  function toggle() {
    const next = !enabled;
    playerRef.current?.setEnabled(next);
    setEnabled(next);
  }

  return { enabled, toggle, setActive, prime, playback, stop, speaking, playbackLevel, engine, problem };
}
