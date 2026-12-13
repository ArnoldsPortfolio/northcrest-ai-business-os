"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BrowserSpeech } from "../voice/browser-speech";
import type { VoicePort } from "../voice/ports";
import { ReplyPlayer } from "../voice/reply-player";
import type { ReplyPlayback } from "../voice/types";
import { WebAudioClipEngine } from "../voice/web-audio-engine";

export function useReplySpeaker(voice: VoicePort) {
  const playerRef = useRef<ReplyPlayer | null>(null);
  const [enabled, setEnabled] = useState(true);

  if (playerRef.current === null) {
    playerRef.current = new ReplyPlayer(voice, new BrowserSpeech(), new WebAudioClipEngine());
  }

  useEffect(() => () => playerRef.current?.stop(), []);

  const stop = useCallback(() => {
    playerRef.current?.stop();
  }, []);

  const playback = useMemo<ReplyPlayback>(
    () => ({
      onSendStart() {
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

  return { enabled, toggle, playback, stop };
}
