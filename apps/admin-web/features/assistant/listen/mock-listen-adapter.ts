import type { ListenPreferencePort } from "./ports";

const STORAGE_KEY = "nc-assistant-auto-activate";

/** Seeded desk. Off until this browser session turns it on. */
export class MockListenPreferenceAdapter implements ListenPreferencePort {
  private autoActivate = false;

  async read(): Promise<boolean> {
    const stored = readStored();
    if (stored !== null) this.autoActivate = stored;
    return this.autoActivate;
  }

  async save(autoActivate: boolean): Promise<boolean> {
    this.autoActivate = autoActivate;
    writeStored(autoActivate);
    return this.autoActivate;
  }
}

function readStored(): boolean | null {
  if (typeof sessionStorage === "undefined") return null;
  const value = sessionStorage.getItem(STORAGE_KEY);
  if (value === null) return null;
  return value === "true";
}

function writeStored(autoActivate: boolean): void {
  if (typeof sessionStorage === "undefined") return;
  sessionStorage.setItem(STORAGE_KEY, autoActivate ? "true" : "false");
}
