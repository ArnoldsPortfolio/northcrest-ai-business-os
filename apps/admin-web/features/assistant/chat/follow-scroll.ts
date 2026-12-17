"use client";

import { useCallback, useEffect, useRef, useState } from "react";

const NEAR_BOTTOM_PX = 160;

export function distanceFromBottom(doc: { scrollHeight: number }, scrollY: number, viewport: number): number {
  return doc.scrollHeight - (scrollY + viewport);
}

/** Follows the newest text only while the reader is already at the bottom. Scrolling up stops it; the jump button brings it back. */
export function useFollowScroll(changeKey: unknown) {
  const following = useRef(true);
  const [atBottom, setAtBottom] = useState(true);

  useEffect(() => {
    const onScroll = () => {
      const near = distanceFromBottom(document.documentElement, window.scrollY, window.innerHeight) < NEAR_BOTTOM_PX;
      following.current = near;
      setAtBottom(near);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // biome-ignore lint/correctness/useExhaustiveDependencies: run on every content change
  useEffect(() => {
    if (!following.current) return;
    window.scrollTo({ top: document.documentElement.scrollHeight });
  }, [changeKey]);

  const jumpToBottom = useCallback(() => {
    following.current = true;
    setAtBottom(true);
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: document.documentElement.scrollHeight, behavior: reduced ? "auto" : "smooth" });
  }, []);

  /** Call when the owner sends: they want to see the answer, wherever they were reading. */
  const followNow = useCallback(() => {
    following.current = true;
  }, []);

  return { atBottom, jumpToBottom, followNow };
}
