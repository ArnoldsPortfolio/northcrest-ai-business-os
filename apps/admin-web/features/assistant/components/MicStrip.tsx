"use client";

import { useEffect, useRef, useState } from "react";
import { noSoundHint, stripHeights } from "../listen/strip";

const COUNT = 24;

/** A live voice-vibration strip: it moves as the microphone hears you, and says so when it hears nothing. */
export function MicStrip({
  readBars,
  reducedMotion = false,
  status = "listening",
  onEnd,
  voiceNote,
  mode = "call",
}: {
  readBars: () => number[];
  reducedMotion?: boolean;
  status?: "listening" | "thinking" | "speaking";
  onEnd?: () => void;
  voiceNote?: string;
  mode?: "off" | "dictate" | "call";
}) {
  const [heights, setHeights] = useState<number[]>(() => stripHeights([], COUNT));
  const [quietMs, setQuietMs] = useState(0);
  const read = useRef(readBars);
  read.current = readBars;

  useEffect(() => {
    let frame = 0;
    let last = performance.now();
    let quiet = 0;
    let shown = 0;
    const draw = (now: number) => {
      const bars = read.current();
      const peak = Math.max(0, ...bars);
      quiet = peak > 0.12 ? 0 : quiet + (now - last);
      last = now;
      setHeights(stripHeights(bars, COUNT, now / 1000));
      if (Math.abs(quiet - shown) > 400 || (quiet === 0 && shown !== 0)) {
        shown = quiet;
        setQuietMs(quiet);
      }
    };
    const tick = (now: number) => {
      draw(now);
      frame = window.requestAnimationFrame(tick);
    };
    if (reducedMotion) {
      const timer = window.setInterval(() => draw(performance.now()), 250);
      return () => {
        window.clearInterval(timer);
      };
    }
    frame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(frame);
  }, [reducedMotion]);

  const hint = noSoundHint(quietMs);
  return (
    <output className="mb-2 block rounded-2xl border border-ink/20 glass-card px-4 py-2" data-mic-strip>
      <div className="flex items-center gap-3">
        <div className="flex h-8 flex-1 items-center justify-center gap-[3px]" role="img" aria-label="Microphone level">
          {heights.map((h, index) => (
            <span
              // biome-ignore lint/suspicious/noArrayIndexKey: fixed-length strip
              key={index}
              aria-hidden
              className="w-[3px] rounded-full bg-accent-strong"
              style={{ height: `${Math.round(h * 100)}%`, transition: reducedMotion ? "none" : "height 70ms linear" }}
            />
          ))}
        </div>
        <p className="shrink-0 text-sm font-bold text-ink">
          {mode === "dictate"
            ? (hint ?? "Dictating… press Enter to send")
            : status === "thinking"
              ? "Thinking…"
              : status === "speaking"
                ? "Speaking…"
                : (hint ?? "Listening… take your time")}
        </p>
        {onEnd ? (
          <button
            type="button"
            onClick={onEnd}
            className="shrink-0 rounded-full bg-red-600 px-3 py-1 text-sm font-medium text-white"
            aria-label={mode === "dictate" ? "Stop dictating" : "End call"}
          >
            {mode === "dictate" ? "Stop" : "End call"}
          </button>
        ) : null}
      </div>
      {voiceNote ? <p className="mt-1 text-xs text-muted">{voiceNote}</p> : null}
    </output>
  );
}
