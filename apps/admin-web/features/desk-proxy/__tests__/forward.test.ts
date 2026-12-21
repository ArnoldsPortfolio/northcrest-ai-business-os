import { describe, expect, it } from "vitest";
import { type IncomingProxy, type ProxyFetch, handleDeskProxy } from "../forward";

const AUDIO = Uint8Array.from([0xff, 0xfb, 0x90, 0x00, 0x80, 0x01]);

function copyBytes(bytes: Uint8Array): ArrayBuffer {
  const copy = new ArrayBuffer(bytes.byteLength);
  new Uint8Array(copy).set(bytes);
  return copy;
}

function asBytes(body: ArrayBuffer): number[] {
  return [...new Uint8Array(body)];
}

describe("desk proxy binary passthrough", () => {
  it("returns audio bytes unchanged and forwards a binary request body", async () => {
    let sent: ArrayBuffer | undefined;
    const fetchImpl: ProxyFetch = async (_url, init) => {
      sent = init.body;
      return {
        status: 200,
        headers: { get: (name) => (name === "content-type" ? "audio/mpeg" : name === "cache-control" ? "no-store" : null) },
        async arrayBuffer() {
          return copyBytes(AUDIO);
        },
      };
    };
    const request: IncomingProxy = {
      method: "POST",
      url: "http://127.0.0.1:8000/v1/assistant/voice",
      header: (name) => {
        if (name === "content-type") return "application/json";
        if (name === "accept") return "audio/mpeg";
        if (name === "cookie") return "nc_session=abc";
        return null;
      },
      arrayBuffer: async () => copyBytes(AUDIO),
    };
    const response = await handleDeskProxy(request, fetchImpl);
    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toBe("audio/mpeg");
    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(asBytes(await response.arrayBuffer())).toEqual([...AUDIO]);
    expect(sent).toBeDefined();
    expect(asBytes(sent as ArrayBuffer)).toEqual([...AUDIO]);
  });

  it("forwards proxy identity headers and Retry-After", async () => {
    let sent: Headers | undefined;
    const fetchImpl: ProxyFetch = async (_url, init) => {
      sent = init.headers;
      return {
        status: 429,
        headers: {
          get: (name) => (name === "content-type" ? "application/json" : name === "retry-after" ? "42" : null),
        },
        async arrayBuffer() {
          return copyBytes(new TextEncoder().encode('{"detail":"Too many attempts. Try again later."}'));
        },
      };
    };
    const request: IncomingProxy = {
      method: "POST",
      url: "http://127.0.0.1:8000/v1/session/login",
      header: (name) => {
        if (name === "content-type") return "application/json";
        if (name === "x-forwarded-for") return "203.0.113.10";
        if (name === "x-forwarded-proto") return "https";
        if (name === "x-real-ip") return "203.0.113.10";
        return null;
      },
      arrayBuffer: async () => copyBytes(new TextEncoder().encode("{}")),
    };
    const response = await handleDeskProxy(request, fetchImpl);
    expect(sent?.get("x-forwarded-for")).toBe("203.0.113.10");
    expect(sent?.get("x-forwarded-proto")).toBe("https");
    expect(sent?.get("x-real-ip")).toBe("203.0.113.10");
    expect(response.status).toBe(429);
    expect(response.headers.get("retry-after")).toBe("42");
  });

  it("keeps a json body and does not read a get body", async () => {
    const payload = copyBytes(new TextEncoder().encode('{"ok":true}'));
    let method = "";
    let sent: ArrayBuffer | undefined;
    const fetchImpl: ProxyFetch = async (_url, init) => {
      method = init.method;
      sent = init.body;
      return {
        status: 200,
        headers: { get: (name) => (name === "content-type" ? "application/json" : null) },
        async arrayBuffer() {
          return payload;
        },
      };
    };
    let read = false;
    const get: IncomingProxy = {
      method: "GET",
      url: "http://127.0.0.1:8000/v1/assistant/voice",
      header: () => null,
      arrayBuffer: async () => {
        read = true;
        return new ArrayBuffer(0);
      },
    };
    const response = await handleDeskProxy(get, fetchImpl);
    expect(read).toBe(false);
    expect(method).toBe("GET");
    expect(sent).toBeUndefined();
    expect(new TextDecoder().decode(await response.arrayBuffer())).toBe('{"ok":true}');
  });
});
