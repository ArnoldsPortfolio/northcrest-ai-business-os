import type { DragRef } from "./move";

/** Phones and tablets cannot use the browser's own drag and drop. This is the same gesture for touch and pen: press, move, let go. */
export const POINTER_DROP = "calendar-pointer-drop";
export type PointerDropDetail = { ref: DragRef; clientY: number };

let lastPointerType = "mouse";

/** True when the browser is about to start a mouse-style drag that should be left to the pointer code instead. */
export function mouseStyleDragAllowed(): boolean {
  return lastPointerType === "mouse";
}

function dropTargetAt(x: number, y: number): Element | null {
  return document.elementFromPoint(x, y)?.closest("[data-drop-day]") ?? null;
}

export function startPointerDrag(event: React.PointerEvent, ref: DragRef, label: string): void {
  lastPointerType = event.pointerType;
  if (event.pointerType === "mouse" || event.button !== 0) return;
  const startX = event.clientX;
  const startY = event.clientY;
  let active = false;
  let ghost: HTMLElement | null = null;
  let over: Element | null = null;
  let lastY = startY;
  let frame = 0;

  // Near the top or bottom edge the page scrolls by itself, so a long day can be crossed in one drag.
  const autoScroll = () => {
    const edge = 72;
    if (lastY < edge) window.scrollBy(0, -14);
    else if (lastY > window.innerHeight - edge) window.scrollBy(0, 14);
    frame = requestAnimationFrame(autoScroll);
  };

  const move = (moveEvent: PointerEvent) => {
    if (!active) {
      if (Math.hypot(moveEvent.clientX - startX, moveEvent.clientY - startY) < 8) return;
      active = true;
      ghost = document.createElement("div");
      ghost.textContent = label;
      ghost.setAttribute("aria-hidden", "true");
      ghost.style.cssText =
        "position:fixed;z-index:80;pointer-events:none;max-width:12rem;padding:4px 10px;border-radius:12px;font-size:12px;background:var(--accent,#0a84ff);color:#fff;box-shadow:0 6px 20px rgba(0,0,0,.35);transform:translate(-50%,-120%)";
      document.body.appendChild(ghost);
      frame = requestAnimationFrame(autoScroll);
    }
    lastY = moveEvent.clientY;
    if (ghost) {
      ghost.style.left = `${moveEvent.clientX}px`;
      ghost.style.top = `${moveEvent.clientY}px`;
    }
    const target = dropTargetAt(moveEvent.clientX, moveEvent.clientY);
    if (target !== over) {
      over?.removeAttribute("data-drop-over");
      target?.setAttribute("data-drop-over", "true");
      over = target;
    }
    moveEvent.preventDefault();
  };

  const finish = (endEvent: PointerEvent, dropped: boolean) => {
    window.removeEventListener("pointermove", move);
    window.removeEventListener("pointerup", up);
    window.removeEventListener("pointercancel", cancel);
    cancelAnimationFrame(frame);
    ghost?.remove();
    if (!active) return;
    const swallow = (clickEvent: Event) => clickEvent.stopPropagation();
    window.addEventListener("click", swallow, { capture: true, once: true });
    setTimeout(() => window.removeEventListener("click", swallow, true), 400);
    const target = dropTargetAt(endEvent.clientX, endEvent.clientY) ?? over;
    over?.removeAttribute("data-drop-over");
    if (dropped && target)
      target.dispatchEvent(new CustomEvent<PointerDropDetail>(POINTER_DROP, { detail: { ref, clientY: endEvent.clientY } }));
  };
  const up = (upEvent: PointerEvent) => finish(upEvent, true);
  const cancel = (cancelEvent: PointerEvent) => finish(cancelEvent, false);

  window.addEventListener("pointermove", move, { passive: false });
  window.addEventListener("pointerup", up);
  window.addEventListener("pointercancel", cancel);
}
