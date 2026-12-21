import type { HealthBlock } from "./types";

export function HealthSection({ health }: { health: HealthBlock }) {
  const railway = health.railway.status === "not_configured" ? "Not configured" : health.railway.status;
  return (
    <section className="space-y-3 rounded-2xl border border-line glass-card p-4">
      <h2 className="text-lg font-medium">Deploy and health</h2>
      <dl className="grid gap-3 sm:grid-cols-2">
        <Stat label="Version" value={health.version} />
        <Stat label="Commit" value={health.commit} />
        <Stat label="Environment" value={health.environment} />
        <Stat label="Uptime" value={uptimeLabel(health.uptime_seconds)} />
        <Stat label="Railway deploy" value={railway} />
      </dl>
    </section>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="font-medium">{value}</dd>
    </div>
  );
}

function uptimeLabel(seconds: number): string {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (hours) return `${hours}h ${minutes}m`;
  if (minutes) return `${minutes}m`;
  return `${seconds}s`;
}
