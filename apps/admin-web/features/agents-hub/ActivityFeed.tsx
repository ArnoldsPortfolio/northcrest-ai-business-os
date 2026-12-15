"use client";

import { relativeTime } from "@/features/shared/time";
import type { FeedItem } from "./activity";

const KIND_LABEL = { agent: "Agent", engineer: "Team", workflow: "Run" } as const;

export function ActivityFeed({ items, now = Date.now() }: { items: FeedItem[]; now?: number }) {
  return (
    <section aria-label="Recent activity" className="space-y-2">
      <h2 className="text-xs font-semibold uppercase tracking-[0.16em] text-muted">Recent activity</h2>
      {items.length === 0 ? <p className="text-sm text-muted">No recent activity.</p> : null}
      <ul className="space-y-2">
        {items.map((item) => (
          <li key={item.id} className="glass-tile rounded-2xl px-3 py-2">
            <div className="flex items-baseline justify-between gap-3">
              <p className="text-sm font-medium text-ink">
                <span className="text-muted">{KIND_LABEL[item.kind]} · </span>
                {item.who}
              </p>
              <time className="shrink-0 text-[11px] text-muted" dateTime={item.at}>
                {relativeTime(item.at, now)}
              </time>
            </div>
            <p className="mt-1 text-sm text-ink/90">{item.action}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
