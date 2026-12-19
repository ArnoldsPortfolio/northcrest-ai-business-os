import { handleDeskProxy } from "@/features/desk-proxy/forward";
import { proxyNotFound, publicProxyTarget } from "@/features/desk-proxy/public";
import type { NextRequest } from "next/server";

const apiUrl = process.env.API_URL || "http://127.0.0.1:8000";

async function proxy(request: NextRequest, path: string[]) {
  const target = publicProxyTarget(apiUrl, ["v1", ...path], request.nextUrl.search);
  if (!target) return proxyNotFound();
  return handleDeskProxy(
    {
      method: request.method,
      url: target,
      header: (name) => request.headers.get(name),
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
