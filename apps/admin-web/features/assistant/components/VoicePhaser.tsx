"use client";

import { useEffect, useRef, useState } from "react";
import { phaserMotion } from "../listen/levels";

const SILENT = [0, 0, 0, 0, 0];

export function VoicePhaser({
  mode,
  readBars,
  readLevel,
  reducedMotion,
}: {
  mode: "listening" | "speaking";
  readBars: () => number[];
  readLevel: () => number;
  reducedMotion: boolean;
}) {
  const motion = phaserMotion(reducedMotion);
  const [bars, setBars] = useState<number[]>(SILENT);
  const [level, setLevel] = useState(0);
  const readBarsRef = useRef(readBars);
  const readLevelRef = useRef(readLevel);
  readBarsRef.current = readBars;
  readLevelRef.current = readLevel;

  useEffect(() => {
    let frame = 0;
    let timer = 0;
    const sample = () => {
      if (mode === "listening") setBars(readBarsRef.current());
      else setLevel(readLevelRef.current());
    };
    sample();
    if (motion === "static") {
      timer = window.setInterval(sample, 200);
      return () => window.clearInterval(timer);
    }
    const tick = () => {
      sample();
      frame = window.requestAnimationFrame(tick);
    };
    frame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(frame);
  }, [mode, motion]);

  if (mode === "speaking") {
    const scale = motion === "live" ? 1 + level * 0.35 : 1;
    return (
      <div className="flex items-center gap-2" data-phaser="speaking" data-motion={motion}>
        <span
          aria-hidden
          className="grid h-8 w-8 place-items-center rounded-full border-2 border-ink bg-paper"
          style={{ transform: `scale(${scale})` }}
        />
        <span className="text-xs font-medium">Speaking</span>
      </div>
    );
  }

  return (
    <div className="flex items-end gap-1" role="img" aria-label="Microphone level" data-phaser="listening" data-motion={motion}>
      {["one", "two", "three", "four", "five"].map((name, index) => (
        <span
          key={name}
          aria-hidden
          className="w-1 rounded-full bg-ink"
          style={{
            height: `${8 + (bars[index] ?? 0) * 24}px`,
            transition: motion === "live" ? "height 80ms linear" : "none",
          }}
        />
      ))}
      <span className="sr-only">Listening</span>
    </div>
  );
}
