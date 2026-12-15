const EVENT = "nc-desk-nav";

/** The home header asks the sidebar to open. The sidebar owns the open state. */
export function requestDeskNav(): void {
  window.dispatchEvent(new Event(EVENT));
}

export function onDeskNav(listener: () => void): () => void {
  window.addEventListener(EVENT, listener);
  return () => window.removeEventListener(EVENT, listener);
}
