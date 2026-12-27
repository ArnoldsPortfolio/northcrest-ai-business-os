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

  it("opens the mailbox form, guesses server names, and posts the details", async () => {
    api.mockResolvedValue({ configured: true });
    const onChanged = vi.fn();
    const { host } = await show([], onChanged);
    await act(async () => button(host, "Connect another mailbox")?.click());
    const field = (label: string) =>
      [...host.querySelectorAll("label")]
        .find((item) => item.textContent?.startsWith(label))
        ?.querySelector("input,select") as HTMLInputElement;
    const type = async (input: HTMLInputElement, value: string) => {
      const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set;
      await act(async () => {
        setter?.call(input, value);
        input.dispatchEvent(new Event("input", { bubbles: true }));
      });
    };
    await type(field("Email address"), "office@shop.example");
    expect(field("Receiving server").value).toBe("imap.shop.example");
    expect(field("Sending server").value).toBe("smtp.shop.example");
    await type(field("App password"), "secret-app-pass");
    await act(async () => button(host, "Connect mailbox")?.click());
    const call = api.mock.calls.find((item) => item[0] === "/v1/mail/imap/connect");
    expect(JSON.parse(call?.[1].body)).toMatchObject({
      address: "office@shop.example",
      imap_host: "imap.shop.example",
      imap_port: 993,
      smtp_port: 465,
    });
    expect(onChanged).toHaveBeenCalledWith("Mailbox connected. Your recent conversations are loading.");
  });

  it("shows the server's reason when the mailbox is refused", async () => {
    api.mockImplementation((path: string) =>
      path.includes("imap/connect")
        ? Promise.reject(new Error(JSON.stringify({ detail: "Use an app password." })))
        : Promise.resolve({ configured: true }),
    );
    const { host } = await show([]);
    await act(async () => button(host, "Connect another mailbox")?.click());
    const inputs = host.querySelectorAll("form input");
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set;
    await act(async () => {
      setter?.call(inputs[0], "a@b.example");
      inputs[0].dispatchEvent(new Event("input", { bubbles: true }));
      setter?.call(inputs[1], "pw");
      inputs[1].dispatchEvent(new Event("input", { bubbles: true }));
    });
    await act(async () => button(host, "Connect mailbox")?.click());
    expect(host.querySelector('form [role="alert"]')?.textContent).toContain("Use an app password.");
  });

  it("offers no sync for a disconnected account", async () => {
    api.mockResolvedValue({ configured: true });
    const { host } = await show([{ ...account, disconnected: true }]);
    expect(host.textContent).toContain("disconnected");
    expect(button(host, "Sync now")).toBeUndefined();
  });
});

describe("Forward email in", () => {
  beforeEach(() => {
    document.body.innerHTML = "";
    api.mockReset();
  });

  it("makes an inbox and shows the key once", async () => {
    api.mockImplementation(async (path: string) =>
      path === "/v1/mail/webhook/connect"
        ? {
            id: "w1",
            key: "ncm_secret",
            endpoint: "https://x.test/v1/webhooks/mail",
            message: "Inbox added. Copy the key now: it is shown only once.",
          }
        : { configured: true },
    );
    const { host, onChanged } = await show([]);
    await act(async () => button(host, "Forward email in")?.click());
    const input = host.querySelector("input[type=email]") as HTMLInputElement;
    await act(async () => {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set?.call(input, "office@summitpeak.example");
      input.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await act(async () => button(host, "Make inbox")?.click());
    expect(host.textContent).toContain("ncm_secret");
    expect(host.textContent).toContain("https://x.test/v1/webhooks/mail");
    await act(async () => button(host, "I saved the key")?.click());
    expect(onChanged).toHaveBeenCalled();
    expect(host.textContent).not.toContain("ncm_secret");
  });

  it("shows a forwarding inbox with a New key button and no Sync", async () => {
    api.mockResolvedValue({ configured: true });
    const { host } = await show([{ ...account, id: "w1", provider: "webhook", address: "inbox@summitpeak.example" }]);
    expect(host.textContent).toContain("Email forwarding");
    expect(host.textContent).toContain("waiting for the first email");
    expect(button(host, "New key")).toBeTruthy();
    expect(button(host, "Sync now")).toBeUndefined();
  });
});
