import { describe, expect, it, vi } from "vitest";
import { GET, POST } from "../../../app/v1/[...path]/route";
import { handleDeskProxy } from "../forward";
import { PublicDeskProxyAllowlist } from "../public";

const allow = new PublicDeskProxyAllowlist();

function request(search = "", headers: Record<string, string> = {}, body?: ArrayBuffer) {
  return {
    method: body ? "POST" : "GET",
    nextUrl: { search },
    headers: { get: (name: string) => headers[name] ?? headers[name.toLowerCase()] ?? null },
    arrayBuffer: async () => body ?? new ArrayBuffer(0),
  };
}

describe("public desk proxy allowlist", () => {
  it("forwards form, pay, unsubscribe, and webhook paths with the query string", () => {
    expect(allow.target("http://127.0.0.1:8000/", ["v1", "f", "tok_abc"], "")).toBe("http://127.0.0.1:8000/v1/f/tok_abc");
    expect(allow.target("http://127.0.0.1:8000", ["v1", "pay", "tok_abc"], "?paid=1")).toBe("http://127.0.0.1:8000/v1/pay/tok_abc?paid=1");
    expect(allow.target("http://127.0.0.1:8000", ["v1", "unsubscribe", "tok_abc"], "")).toBe(
      "http://127.0.0.1:8000/v1/unsubscribe/tok_abc",
    );
    expect(allow.target("http://127.0.0.1:8000", ["v1", "webhooks", "signalwire", "sms"], "")).toBe(
      "http://127.0.0.1:8000/v1/webhooks/signalwire/sms",
    );
    expect(allow.target("http://127.0.0.1:8000", ["v1", "sms-policy", "summit-peak-ab12cd"], "")).toBe(
      "http://127.0.0.1:8000/v1/sms-policy/summit-peak-ab12cd",
    );
  });

  it("forwards mail OAuth callbacks with the query string", () => {
    expect(allow.target("http://127.0.0.1:8000", ["v1", "mail", "gmail", "callback"], "?code=abc&state=xyz")).toBe(
      "http://127.0.0.1:8000/v1/mail/gmail/callback?code=abc&state=xyz",
    );
    expect(allow.target("http://127.0.0.1:8000", ["v1", "mail", "outlook", "callback"], "?code=abc&state=xyz")).toBe(
      "http://127.0.0.1:8000/v1/mail/outlook/callback?code=abc&state=xyz",
    );
  });

  it("forwards connector OAuth callbacks with the query string", () => {
    expect(allow.target("http://127.0.0.1:8000", ["v1", "connections", "hubspot", "callback"], "?code=abc&state=xyz")).toBe(
      "http://127.0.0.1:8000/v1/connections/hubspot/callback?code=abc&state=xyz",
    );
    expect(allow.target("http://127.0.0.1:8000", ["v1", "connections", "salesforce", "callback"], "?code=abc&state=xyz")).toBe(
      "http://127.0.0.1:8000/v1/connections/salesforce/callback?code=abc&state=xyz",
    );
    expect(allow.target("http://127.0.0.1:8000", ["v1", "connections", "jobber", "callback"], "?code=abc&state=xyz")).toBe(
      "http://127.0.0.1:8000/v1/connections/jobber/callback?code=abc&state=xyz",
    );
    expect(allow.target("http://127.0.0.1:8000", ["v1", "connections", "quickbooks", "callback"], "?code=abc&realmId=555&state=xyz")).toBe(
      "http://127.0.0.1:8000/v1/connections/quickbooks/callback?code=abc&realmId=555&state=xyz",
    );
    expect(allow.target("http://127.0.0.1:8000", ["v1", "bank-feed", "callback"], "?state=xyz")).toBe(
      "http://127.0.0.1:8000/v1/bank-feed/callback?state=xyz",
    );
  });

  it("forwards the Meta ads sign-in return and nothing else under /v1/ads", () => {
    expect(allow.target("http://127.0.0.1:8000", ["v1", "ads", "meta", "callback"], "?code=abc&state=xyz")).toBe(
      "http://127.0.0.1:8000/v1/ads/meta/callback?code=abc&state=xyz",
    );
    for (const path of [
      ["v1", "ads", "meta", "start"],
      ["v1", "ads", "meta", "report"],
      ["v1", "ads", "meta", "sync"],
      ["v1", "ads", "other", "callback"],
    ]) {
      expect(allow.target("http://127.0.0.1:8000", path, "")).toBeNull();
    }
  });

  it("refuses staff API paths and anything outside the public roots", () => {
    const blocked = [
      ["v1", "leads"],
      ["v1", "session", "login"],
      ["v1", "sales", "customers"],
      ["v1", "f"],
      ["health"],
      ["v1", "..", "docs"],
      ["v1", "mail"],
      ["v1", "mail", "overview"],
      ["v1", "mail", "threads"],
      ["v1", "mail", "gmail"],
      ["v1", "mail", "gmail", "start"],
      ["v1", "mail", "gmail", "status"],
      ["v1", "mail", "gmail", "callback", "extra"],
      ["v1", "mail", "outlook", "start"],
      ["v1", "mail", "outlook", "status"],
      ["v1", "mail", "accounts", "acc_1", "sync"],
      ["v1", "mail", "imap", "callback"],
      ["v1", "mail", "imap", "connect"],
      ["v1", "mail", "imap", "status"],
      ["v1", "connections"],
      ["v1", "connections", "hubspot"],
      ["v1", "connections", "hubspot", "start"],
      ["v1", "connections", "hubspot", "export"],
      ["v1", "connections", "hubspot", "disconnect"],
      ["v1", "connections", "hubspot", "callback", "extra"],
      ["v1", "connections", "salesforce", "start"],
      ["v1", "connections", "jobber", "export"],
      ["v1", "connections", "quickbooks", "sync"],
      ["v1", "connections", "unknown", "callback"],
      ["v1", "bank-feed"],
      ["v1", "bank-feed", "status"],
      ["v1", "bank-feed", "link"],
      ["v1", "bank-feed", "sync"],
      ["v1", "bank-feed", "disconnect"],
      ["v1", "bank-feed", "callback", "extra"],
      [],
    ];
    for (const path of blocked) {
      expect(allow.target("http://127.0.0.1:8000", path, "")).toBeNull();
    }
  });
});

describe("public desk proxy route", () => {
  it("returns 404 for a staff path and does not call upstream", async () => {
    const fetchImpl = vi.fn();
    vi.stubGlobal("fetch", fetchImpl);
    const response = await GET(request() as never, { params: Promise.resolve({ path: ["leads"] }) });
    expect(response.status).toBe(404);
    expect(fetchImpl).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });

  it("returns 404 for staff mail paths and does not call upstream", async () => {
    const fetchImpl = vi.fn();
    vi.stubGlobal("fetch", fetchImpl);
    for (const path of [
      ["mail", "overview"],
      ["mail", "gmail", "start"],
      ["mail", "gmail", "status"],
      ["mail", "outlook", "start"],
      ["mail", "imap", "connect"],
      ["mail", "imap", "status"],
    ]) {
      const response = await GET(request() as never, { params: Promise.resolve({ path }) });
      expect(response.status).toBe(404);
    }
    expect(fetchImpl).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });

  it("forwards the Gmail OAuth callback with the query string", async () => {
    const fetchImpl = vi.fn(async (_url: string) => ({
      status: 303,
      headers: {
        get: (name: string) =>
          name === "location" ? "https://desk.example.test/mail?gmail=connected" : name === "content-type" ? "text/plain" : null,
      },
      arrayBuffer: async () => new ArrayBuffer(0),
    }));
    vi.stubGlobal("fetch", fetchImpl);
    const response = await GET(request("?code=good&state=signed") as never, {
      params: Promise.resolve({ path: ["mail", "gmail", "callback"] }),
    });
    expect(response.status).toBe(303);
    expect(response.headers.get("location")).toBe("https://desk.example.test/mail?gmail=connected");
    expect(String(fetchImpl.mock.calls[0]?.[0]).endsWith("/v1/mail/gmail/callback?code=good&state=signed")).toBe(true);
    vi.unstubAllGlobals();
  });

  it("forwards the Outlook OAuth callback with the query string", async () => {
    const fetchImpl = vi.fn(async (_url: string) => ({
      status: 303,
      headers: {
        get: (name: string) =>
          name === "location" ? "https://desk.example.test/mail?outlook=connected" : name === "content-type" ? "text/plain" : null,
      },
      arrayBuffer: async () => new ArrayBuffer(0),
    }));
    vi.stubGlobal("fetch", fetchImpl);
    const response = await GET(request("?code=good&state=signed") as never, {
      params: Promise.resolve({ path: ["mail", "outlook", "callback"] }),
    });
    expect(response.status).toBe(303);
    expect(response.headers.get("location")).toBe("https://desk.example.test/mail?outlook=connected");
    expect(String(fetchImpl.mock.calls[0]?.[0]).endsWith("/v1/mail/outlook/callback?code=good&state=signed")).toBe(true);
    vi.unstubAllGlobals();
  });

  it("returns 404 for staff connection and bank-feed paths and does not call upstream", async () => {
    const fetchImpl = vi.fn();
    vi.stubGlobal("fetch", fetchImpl);
    for (const path of [
      ["connections"],
      ["connections", "hubspot", "start"],
      ["connections", "hubspot", "export"],
      ["connections", "salesforce", "disconnect"],
      ["connections", "quickbooks", "sync"],
      ["connections", "unknown", "callback"],
      ["bank-feed", "status"],
      ["bank-feed", "link"],
      ["bank-feed", "sync"],
      ["bank-feed", "disconnect"],
    ]) {
      const response = await GET(request() as never, { params: Promise.resolve({ path }) });
      expect(response.status).toBe(404);
    }
    expect(fetchImpl).not.toHaveBeenCalled();
    vi.unstubAllGlobals();
  });

  it("forwards connector OAuth callbacks with the query string and the API redirect", async () => {
    const cases = [
      {
        path: ["connections", "hubspot", "callback"],
        search: "?code=good&state=signed",
        location: "https://desk.example.test/import?connected=hubspot",
        upstream: "/v1/connections/hubspot/callback?code=good&state=signed",
      },
      {
        path: ["connections", "salesforce", "callback"],
        search: "?code=good&state=signed",
        location: "https://desk.example.test/import?connected=salesforce",
        upstream: "/v1/connections/salesforce/callback?code=good&state=signed",
      },
      {
        path: ["connections", "jobber", "callback"],
        search: "?code=good&state=signed",
        location: "https://desk.example.test/import?connected=jobber",
        upstream: "/v1/connections/jobber/callback?code=good&state=signed",
      },
      {
        path: ["connections", "quickbooks", "callback"],
        search: "?code=good&realmId=555&state=signed",
        location: "https://desk.example.test/settings/setup?connected=quickbooks",
        upstream: "/v1/connections/quickbooks/callback?code=good&realmId=555&state=signed",
      },
      {
        path: ["bank-feed", "callback"],
        search: "?state=signed",
        location: "https://desk.example.test/settings/setup?bank=connected",
        upstream: "/v1/bank-feed/callback?state=signed",
      },
    ];
    for (const item of cases) {
      const fetchImpl = vi.fn(async (_url: string) => ({
        status: 303,
        headers: {
          get: (name: string) => (name === "location" ? item.location : name === "content-type" ? "text/plain" : null),
        },
        arrayBuffer: async () => new ArrayBuffer(0),
      }));
      vi.stubGlobal("fetch", fetchImpl);
      const response = await GET(request(item.search) as never, { params: Promise.resolve({ path: item.path }) });
      expect(response.status).toBe(303);
      expect(response.headers.get("location")).toBe(item.location);
      expect(String(fetchImpl.mock.calls[0]?.[0]).endsWith(item.upstream)).toBe(true);
      vi.unstubAllGlobals();
    }
  });

  it("forwards a public form path", async () => {
    const fetchImpl = vi.fn(async (_url: string) => ({
      status: 200,
      headers: { get: (name: string) => (name === "content-type" ? "text/html" : null) },
      arrayBuffer: async () => new TextEncoder().encode("<html>form</html>").buffer,
    }));
    vi.stubGlobal("fetch", fetchImpl);
    const response = await GET(request() as never, { params: Promise.resolve({ path: ["f", "sample-token-0123456789abcdef"] }) });
    expect(response.status).toBe(200);
    expect(String(fetchImpl.mock.calls[0]?.[0]).endsWith("/v1/f/sample-token-0123456789abcdef")).toBe(true);
    vi.unstubAllGlobals();
  });

  it("forwards a SignalWire webhook with the signature and raw body", async () => {
    const raw = new TextEncoder().encode("From=%2B15551212&Body=hi");
    let sent: ArrayBuffer | undefined;
    let signature: string | null = null;
    const fetchImpl = vi.fn(async (_url: string, init: { headers: Headers; body?: ArrayBuffer }) => {
      sent = init.body;
      signature = init.headers.get("x-signalwire-signature");
      return {
        status: 200,
        headers: { get: (name: string) => (name === "content-type" ? "text/xml" : null) },
        arrayBuffer: async () => new TextEncoder().encode("<Response/>").buffer,
      };
    });
    vi.stubGlobal("fetch", fetchImpl);
    const response = await POST(
      request("", { "content-type": "application/x-www-form-urlencoded", "x-signalwire-signature": "sig-1" }, raw.buffer) as never,
      { params: Promise.resolve({ path: ["webhooks", "signalwire", "sms"] }) },
    );
    expect(response.status).toBe(200);
    expect(signature).toBe("sig-1");
    expect(sent).toBeDefined();
    expect(new TextDecoder().decode(sent)).toBe("From=%2B15551212&Body=hi");
    expect(String(fetchImpl.mock.calls[0]?.[0]).endsWith("/v1/webhooks/signalwire/sms")).toBe(true);
    vi.unstubAllGlobals();
  });
});

describe("desk proxy signature headers", () => {
  it("keeps X-SignalWire-Signature on the upstream call", async () => {
    let signature: string | null = null;
    const response = await handleDeskProxy(
      {
        method: "POST",
        url: "http://127.0.0.1:8000/v1/webhooks/signalwire/sms",
        header: (name) =>
          name === "x-signalwire-signature" ? "keep-me" : name === "content-type" ? "application/x-www-form-urlencoded" : null,
        arrayBuffer: async () => new TextEncoder().encode("Body=hi").buffer,
      },
      async (_url, init) => {
        signature = init.headers.get("x-signalwire-signature");
        return {
          status: 200,
          headers: { get: () => "text/xml" },
          arrayBuffer: async () => new ArrayBuffer(0),
        };
      },
    );
    expect(response.status).toBe(200);
    expect(signature).toBe("keep-me");
  });
});
