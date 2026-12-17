"use client";

import { useEffect } from "react";
import { SCALE_KEY, readScale, scaleAfterKey } from "./text-scale";

function apply(scale: number) {
  document.documentElement.style.fontSize = `${scale * 100}%`;
}

/** Cmd or Ctrl with + or - changes the text size. Cmd or Ctrl with 0 resets it. The choice is remembered. */
export function TextScale() {
  useEffect(() => {
    let scale = readScale(window.localStorage);
    apply(scale);
    function onKey(event: KeyboardEvent) {
      if (!(event.metaKey || event.ctrlKey) || event.altKey) return;
      const next = scaleAfterKey(event.key, scale);
      if (next === null) return;
      event.preventDefault();
      scale = next;
      apply(scale);
      try {
        window.localStorage.setItem(SCALE_KEY, String(scale));
      } catch {
        // Private mode: the size still changes for this visit.
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return null;
}
