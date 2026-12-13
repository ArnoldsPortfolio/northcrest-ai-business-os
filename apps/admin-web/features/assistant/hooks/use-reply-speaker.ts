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
  const [enabled, setEnabled] = useState(true);
  const [speaking, setSpeaking] = useState(false);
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
        void playerRef.current?.play(cleaned).catch(() => undefined);
      },
    }),
    [],
  );

  function toggle() {
    const next = !enabled;
    playerRef.current?.setEnabled(next);
    setEnabled(next);
  }

  return { enabled, toggle, playback, stop, speaking, playbackLevel };
}
