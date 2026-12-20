import { deskProxyTarget, proxyNotFound } from "@/features/desk-proxy/allowlist";
import { handleDeskProxy } from "@/features/desk-proxy/forward";
import type { NextRequest } from "next/server";

const apiUrl = process.env.API_URL || "http://127.0.0.1:8000";

function forwardedHeader(request: NextRequest, name: string): string | null {
  const current = request.headers.get(name);
  if (current) return current;
  if (name === "x-forwarded-proto") return request.nextUrl?.protocol?.replace(":", "") ?? null;
  return null;
}

async function proxy(request: NextRequest, path: string[]) {
  const target = deskProxyTarget(apiUrl, path, request.nextUrl.search);
  if (!target) return proxyNotFound();
  return handleDeskProxy(
    {
      method: request.method,
      url: target,
      header: (name) => forwardedHeader(request, name),
      arrayBuffer: () => request.arrayBuffer(),
    },
    (url, init) => fetch(url, init),
  );
}

type Context = { params: Promise<{ path: string[] }> };

export async function GET(request: NextRequest, context: Context) {
  const { path } = await context.params;
  return proxy(request, path);
}

export async function POST(request: NextRequest, context: Context) {
  const { path } = await context.params;
  return proxy(request, path);
}

export async function PUT(request: NextRequest, context: Context) {
  const { path } = await context.params;
  return proxy(request, path);
}

export async function PATCH(request: NextRequest, context: Context) {
  const { path } = await context.params;
  return proxy(request, path);
}

export async function DELETE(request: NextRequest, context: Context) {
  const { path } = await context.params;
  return proxy(request, path);
}
