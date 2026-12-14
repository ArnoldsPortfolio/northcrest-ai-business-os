import { DeskHealth } from "@/features/desk-health/status";

export const dynamic = "force-dynamic";

export function GET(): Response {
  const body = DeskHealth.fromEnv({
    NORTHCREST_VERSION: process.env.NORTHCREST_VERSION,
    VERCEL_GIT_COMMIT_SHA: process.env.VERCEL_GIT_COMMIT_SHA,
    RAILWAY_GIT_COMMIT_SHA: process.env.RAILWAY_GIT_COMMIT_SHA,
  }).body();
  return Response.json(body, { headers: { "cache-control": "no-store" } });
}
