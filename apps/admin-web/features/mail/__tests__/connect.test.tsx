// @vitest-environment happy-dom
import { act } from "react";
import { createRoot } from "react-dom/client";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MailConnectPanel } from "../MailConnectPanel";
import type { Account } from "../mail";

const api = vi.fn();
vi.mock("@/lib/api", () => ({ api: (...args: unknown[]) => api(...args) }));

const account: Account = {
  id: "a1",
  label: "Office",
  address: "office@summitpeak.example",
  provider: "gmail",
  last_synced_at: null,
  sync_error: "",
  failed: false,
  disconnected: false,
};

async function show(accounts: Account[], onChanged = vi.fn()) {
  const host = document.createElement("div");
  document.body.appendChild(host);
  await act(async () => createRoot(host).render(<MailConnectPanel accounts={accounts} onChanged={onChanged} />));
  return { host, onChanged };
}

const button = (host: HTMLElement, text: string) => [...host.querySelectorAll("button")].find((item) => item.textContent?.includes(text));

describe("Connect an inbox panel", () => {
  beforeEach(() => {
    document.body.innerHTML = "";
    api.mockReset();
  });

  it("says when Gmail is not set up and disables Connect", async () => {
    api.mockResolvedValue({ configured: false });
    const { host } = await show([]);
    expect(host.textContent).toContain("Gmail is not set up for this app yet");
    expect(host.textContent).toContain("Outlook is not set up for this app yet");
    expect(button(host, "Connect Gmail")?.hasAttribute("disabled")).toBe(true);
    expect(button(host, "Connect Outlook")?.hasAttribute("disabled")).toBe(true);
  });

  it("marks the consent wording as a placeholder", async () => {
    api.mockResolvedValue({ configured: true });
    const { host } = await show([]);
    expect(host.textContent).toContain("Placeholder");
  });

  it("syncs and disconnects a connected address", async () => {
    api.mockResolvedValue({ configured: true });
    const { host, onChanged } = await show([account]);
    expect(host.textContent).toContain("office@summitpeak.example");
    await act(async () => button(host, "Sync now")?.click());
    expect(api).toHaveBeenCalledWith("/v1/mail/accounts/a1/sync", expect.objectContaining({ method: "POST" }));
    expect(onChanged).toHaveBeenCalledWith("Mailbox synced");
    await act(async () => button(host, "Disconnect")?.click());
    expect(api).toHaveBeenCalledWith("/v1/mail/accounts/a1/disconnect", expect.objectContaining({ method: "POST" }));
  });

  it("shows the server's reason when a sync fails", async () => {
    api.mockImplementation((path: string) =>
      path.includes("sync")
        ? Promise.reject(new Error(JSON.stringify({ detail: "Gmail sign-in expired. Connect Gmail again." })))
        : Promise.resolve({ configured: true }),
    );
    const { host } = await show([account]);
    await act(async () => button(host, "Sync now")?.click());
    expect(host.querySelector('[role="alert"]')?.textContent).toContain("Connect Gmail again");
  });

  it("lists an Outlook account with its provider", async () => {
    api.mockResolvedValue({ configured: true });
    const { host } = await show([{ ...account, id: "o1", provider: "outlook", address: "shop@summitpeak.example" }]);
    expect(host.textContent).toContain("shop@summitpeak.example (Outlook)");
    expect(button(host, "Connect another Outlook")).toBeDefined();
    expect(button(host, "Connect Gmail")).toBeDefined();
  });

  it("offers no sync for a disconnected account", async () => {
    api.mockResolvedValue({ configured: true });
    const { host } = await show([{ ...account, disconnected: true }]);
    expect(host.textContent).toContain("disconnected");
    expect(button(host, "Sync now")).toBeUndefined();
  });
});
