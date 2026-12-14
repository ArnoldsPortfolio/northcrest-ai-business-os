export type DeskHealthBody = { ok: true; version: string };

export type HealthEnv = {
  NORTHCREST_VERSION?: string;
  VERCEL_GIT_COMMIT_SHA?: string;
  RAILWAY_GIT_COMMIT_SHA?: string;
};

const DEV_VERSION = "dev";

/** Desk probe. No session and no hosting details. */
export class DeskHealth {
  constructor(private readonly version: string) {}

  body(): DeskHealthBody {
    return { ok: true, version: this.version };
  }

  static fromEnv(env: HealthEnv): DeskHealth {
    const named = env.NORTHCREST_VERSION?.trim();
    if (named) return new DeskHealth(named);
    const commit = env.VERCEL_GIT_COMMIT_SHA?.trim() || env.RAILWAY_GIT_COMMIT_SHA?.trim();
    if (commit) return new DeskHealth(commit);
    return new DeskHealth(DEV_VERSION);
  }
}
