"use client";

import { type RefObject, useEffect } from "react";
import type { StudioCamera } from "../studio-camera";

const DRAG_THRESHOLD = 4;

type Drag = { x: number; y: number; pan: boolean; moved: boolean };

function isTyping(target: EventTarget | null): boolean {
  return target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement;
}

/** Wires pointer, wheel and keyboard input on the studio surface to the camera. Cards bubble their events up to it. */
export function useStudioInput(surface: RefObject<HTMLElement | null>, camera: StudioCamera) {
  useEffect(() => {
    const element = surface.current;
    if (!element) return;
    let drag: Drag | null = null;

    const fractionY = (event: PointerEvent) => {
      const rect = element.getBoundingClientRect();
      return (event.clientY - rect.top) / rect.height;
    };
    const onMove = (event: PointerEvent) => {
      camera.pointerMoved(fractionY(event));
      if (!drag) return;
      const dx = event.clientX - drag.x;
      const dy = event.clientY - drag.y;
      if (!drag.moved && Math.hypot(dx, dy) < DRAG_THRESHOLD) return;
      drag.moved = true;
      drag.x = event.clientX;
      drag.y = event.clientY;
      if (drag.pan) camera.pan(dx, dy);
      else camera.orbit(dx, dy);
    };
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      // Keep `moved` until the click that follows the drag has been swallowed.
      setTimeout(() => {
        drag = null;
      }, 0);
    };
    const onDown = (event: PointerEvent) => {
      const flat = camera.getSnapshot().mode === "2d";
      drag = { x: event.clientX, y: event.clientY, pan: flat || event.button !== 0 || event.shiftKey, moved: false };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    };
    const onClickCapture = (event: MouseEvent) => {
      if (!drag?.moved) return;
      event.stopPropagation();
      event.preventDefault();
    };
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      camera.zoomBy(Math.exp(-event.deltaY * 0.0015));
    };
    const onKey = (event: KeyboardEvent) => {
      if (isTyping(event.target) || event.metaKey || event.ctrlKey) return;
      const handled = handleKey(camera, event.key);
      if (handled) event.preventDefault();
    };
    const onContext = (event: Event) => event.preventDefault();

    element.addEventListener("pointermove", onMove);
    element.addEventListener("pointerdown", onDown);
    element.addEventListener("click", onClickCapture, true);
    element.addEventListener("wheel", onWheel, { passive: false });
    element.addEventListener("keydown", onKey);
    element.addEventListener("contextmenu", onContext);
    return () => {
      element.removeEventListener("pointermove", onMove);
      element.removeEventListener("pointerdown", onDown);
      element.removeEventListener("click", onClickCapture, true);
      element.removeEventListener("wheel", onWheel);
      element.removeEventListener("keydown", onKey);
      element.removeEventListener("contextmenu", onContext);
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
  }, [surface, camera]);
}

const ARROWS: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

function handleKey(camera: StudioCamera, key: string): boolean {
  const arrow = ARROWS[key];
  if (arrow) {
    camera.panByKey(arrow[0], arrow[1]);
    return true;
  }
  if (key === "+" || key === "=") camera.zoomBy(1.25);
  else if (key === "-") camera.zoomBy(1 / 1.25);
  else if (key === "f" || key === "F") camera.fit();
  else if (key === "r" || key === "R") camera.reset();
  else if (key === "2") camera.setMode("2d");
  else if (key === "3") camera.setMode("3d");
  else return false;
  return true;
}
