"use client";

import { type RefObject, useCallback, useEffect, useRef, useState } from "react";

const NEAR_BOTTOM_PX = 160;

export function distanceFromBottom(doc: { scrollHeight: number }, scrollY: number, viewport: number): number {
  return doc.scrollHeight - (scrollY + viewport);
}

/** Follows the newest text only while the reader is already at the bottom. Scrolling up stops it; the jump button brings it back. */
export function useFollowScroll(changeKey: unknown, scroller?: RefObject<HTMLElement | null>) {
  const following = useRef(true);
  const [atBottom, setAtBottom] = useState(true);

  useEffect(() => {
    const box = scroller?.current;
    const onScroll = () => {
      const near = box
        ? distanceFromBottom(box, box.scrollTop, box.clientHeight) < NEAR_BOTTOM_PX
        : distanceFromBottom(document.documentElement, window.scrollY, window.innerHeight) < NEAR_BOTTOM_PX;
      following.current = near;
      setAtBottom(near);
    };
    const target: HTMLElement | Window = box ?? window;
    target.addEventListener("scroll", onScroll, { passive: true });
    return () => target.removeEventListener("scroll", onScroll);
  }, [scroller]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: run on every content change
  useEffect(() => {
    if (!following.current) return;
    const box = scroller?.current;
    if (box) box.scrollTo({ top: box.scrollHeight });
    else window.scrollTo({ top: document.documentElement.scrollHeight });
  }, [changeKey]);

  const jumpToBottom = useCallback(() => {
    following.current = true;
    setAtBottom(true);
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const behavior = reduced ? "auto" : "smooth";
    const box = scroller?.current;
    if (box) box.scrollTo({ top: box.scrollHeight, behavior });
    else window.scrollTo({ top: document.documentElement.scrollHeight, behavior });
  }, [scroller]);

  /** Call when the owner sends: they want to see the answer, wherever they were reading. */
  const followNow = useCallback(() => {
    following.current = true;
  }, []);

  return { atBottom, jumpToBottom, followNow };
}
