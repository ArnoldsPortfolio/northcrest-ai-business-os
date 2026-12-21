export type ProxyCall = {
  method: string;
  url: string;
  cookie: string | null;
  contentType: string | null;
  accept: string | null;
  body: ArrayBuffer | null;
};

export type HeaderBag = { get(name: string): string | null };

export type ProxyUpstream = {
  status: number;
  headers: HeaderBag;
  arrayBuffer(): Promise<ArrayBuffer>;
  body?: ReadableStream<Uint8Array> | null;
};

export type ProxyFetch = (
  url: string,
  init: { method: string; headers: Headers; body?: ArrayBuffer; redirect?: RequestRedirect },
) => Promise<ProxyUpstream>;

export type ProxyResult = {
  status: number;
  contentType: string | null;
  setCookie: string | null;
  cacheControl: string | null;
  location: string | null;
  retryAfter: string | null;
  body: ArrayBuffer;
};

const NO_BODY = new Set(["GET", "HEAD"]);

/** Headers the API needs for sessions, HTML forms, and signed webhooks. */
export const PROXY_REQUEST_HEADERS = [
  "cookie",
  "content-type",
  "accept",
  "x-signalwire-signature",
  "stripe-signature",
  "x-hub-signature-256",
  "x-hub-signature",
  "x-forwarded-for",
  "x-forwarded-proto",
  "x-real-ip",
] as const;

export function copyProxyHeaders(header: (name: string) => string | null): Headers {
  const headers = new Headers();
  for (const name of PROXY_REQUEST_HEADERS) {
    const value = header(name);
    if (value) headers.set(name, value);
  }
  return headers;
}

export async function readProxyBody(method: string, readBytes: () => Promise<ArrayBuffer>): Promise<ArrayBuffer | null> {
  if (NO_BODY.has(method)) return null;
  return readBytes();
}

export async function forwardDeskProxy(call: ProxyCall, fetchImpl: ProxyFetch): Promise<ProxyResult> {
  const headers = copyProxyHeaders((name) => {
    if (name === "cookie") return call.cookie;
    if (name === "content-type") return call.contentType;
    if (name === "accept") return call.accept;
    return null;
  });
  const init: { method: string; headers: Headers; body?: ArrayBuffer } = { method: call.method, headers };
  if (call.body) init.body = call.body;
  const upstream = await fetchImpl(call.url, init);
  return {
    status: upstream.status,
    contentType: upstream.headers.get("content-type"),
    setCookie: upstream.headers.get("set-cookie"),
    cacheControl: upstream.headers.get("cache-control"),
    location: upstream.headers.get("location"),
    retryAfter: upstream.headers.get("retry-after"),
    body: await upstream.arrayBuffer(),
  };
}

export function proxyResponse(result: ProxyResult): Response {
  const headers = new Headers();
  if (result.setCookie) headers.set("set-cookie", result.setCookie);
  if (result.cacheControl) headers.set("cache-control", result.cacheControl);
  if (result.location) headers.set("location", result.location);
  if (result.retryAfter) headers.set("retry-after", result.retryAfter);
  headers.set("content-type", result.contentType || "application/json");
  return new Response(result.body, { status: result.status, headers });
}

export type IncomingProxy = {
  method: string;
  url: string;
  header(name: string): string | null;
  arrayBuffer(): Promise<ArrayBuffer>;
};

/** Forwards the desk call as bytes so audio is not decoded as text. Event streams stay open. */
export async function handleDeskProxy(request: IncomingProxy, fetchImpl: ProxyFetch): Promise<Response> {
  const body = await readProxyBody(request.method, () => request.arrayBuffer());
  const headers = copyProxyHeaders((name) => request.header(name));
  const init: { method: string; headers: Headers; body?: ArrayBuffer; redirect?: RequestRedirect } = {
    method: request.method,
    headers,
    redirect: "manual",
  };
  if (body) init.body = body;
  const upstream = await fetchImpl(request.url, init);
  const type = upstream.headers.get("content-type") || "";
  if (type.includes("text/event-stream") && upstream.body) {
    const out = new Headers();
    out.set("content-type", "text/event-stream");
    out.set("cache-control", "no-cache");
    out.set("x-accel-buffering", "no");
    return new Response(upstream.body, { status: upstream.status, headers: out });
  }
  return proxyResponse({
    status: upstream.status,
    contentType: type || null,
    setCookie: upstream.headers.get("set-cookie"),
    cacheControl: upstream.headers.get("cache-control"),
    location: upstream.headers.get("location"),
    retryAfter: upstream.headers.get("retry-after"),
    body: await upstream.arrayBuffer(),
  });
}
