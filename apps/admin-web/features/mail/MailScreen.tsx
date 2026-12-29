"use client";

import { PageHeader } from "@/components/page-header";
import { EmptyState, ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { AlertTriangle, Paperclip, RefreshCw, Search } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { AnalyticsScreen } from "./AnalyticsScreen";
import { MailConnectPanel } from "./MailConnectPanel";
import { ThreadPane } from "./ThreadPane";
import {
  CARDS,
  type Counts,
  type Filters,
  LIST_TITLES,
  type ListKey,
  NO_FILTERS,
  type Overview,
  PRIORITY_LABEL,
  type Thread,
  accountsWithProblems,
  age,
  filtersFromParams,
  followUpLabel,
  priorityTone,
  serverDetail,
  sinceLabel,
  threadsPath,
  toParams,
  waited,
} from "./mail";

type Load<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: T };

/** The email dashboard: five cards, a daily summary, one combined inbox, and the open conversation beside it. */
export function MailScreen() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const filters = filtersFromParams((key) => params.get(key));
  const openId = params.get("thread");
  const analytics = params.get("view") === "analytics";

  const [overview, setOverview] = useState<Load<Overview>>({ status: "loading" });
  const [list, setList] = useState<Load<Thread[]>>({ status: "loading" });
  const [notice, setNotice] = useState("");
  const [typed, setTyped] = useState(filters.q);

  const go = useCallback(
    (next: Filters, thread?: string | null) => {
      const query = toParams(next, thread).toString();
      router.replace(query ? `${pathname}?${query}` : pathname);
    },
    [pathname, router],
  );

  const showView = useCallback(
    (view: "inbox" | "analytics", thread?: string) => {
      const next = new URLSearchParams(params.toString());
      if (view === "analytics") next.set("view", "analytics");
      else next.delete("view");
      if (thread) next.set("thread", thread);
      else if (view === "analytics") next.delete("thread");
      const query = next.toString();
      router.replace(query ? `${pathname}?${query}` : pathname);
    },
    [params, pathname, router],
  );

  const loadOverview = useCallback(() => {
    api<Overview>("/v1/mail/overview")
      .then((data) => setOverview({ status: "ready", data }))
      .catch((reason: Error) =>
        setOverview({ status: "error", message: serverDetail(reason).startsWith("Email is for") ? serverDetail(reason) : "" }),
      );
  }, []);

  const query = threadsPath(filters);
  // biome-ignore lint/correctness/useExhaustiveDependencies: the path string already carries every filter
  const loadList = useCallback(() => {
    api<{ threads: Thread[] }>(query)
      .then((body) => setList({ status: "ready", data: body.threads }))
      .catch(() => setList({ status: "error", message: "" }));
  }, [query]);

  useEffect(loadOverview, [loadOverview]);
  useEffect(loadList, [loadList]);
  useEffect(() => setTyped(filters.q), [filters.q]);

  // A short pause after typing, so search does not fire on every key.
  // biome-ignore lint/correctness/useExhaustiveDependencies: only typing should schedule a search
  useEffect(() => {
    if (typed === filters.q) return;
    const timer = setTimeout(() => go({ ...filters, q: typed }, openId), 300);
    return () => clearTimeout(timer);
  }, [typed]);

  useEffect(() => {
    const found = (["gmail", "outlook"] as const).find((key) => params.get(key));
    if (!found) return;
    const name = found === "gmail" ? "Gmail" : "Outlook";
    const messages: Record<string, string> = {
      connected: `${name} connected. Your recent conversations are loading.`,
      cancelled: `${name} was not connected. You can try again any time.`,
      failed: `${name} could not be connected. Try again, or check the setup steps.`,
    };
    setNotice(messages[params.get(found) ?? ""] ?? "");
    const next = new URLSearchParams(params.toString());
    next.delete(found);
    const query = next.toString();
    router.replace(query ? `${pathname}?${query}` : pathname);
  }, []);

  function changed(message: string) {
    setNotice(message);
    loadOverview();
    loadList();
  }

  async function loadSample() {
    try {
      await api("/v1/mail/sample", { method: "POST", body: "{}" });
      changed("Sample mail added");
    } catch {
      setNotice("Sample mail could not be added.");
    }
  }

  if (overview.status === "loading") {
    return (
      <div className="space-y-4">
        <PageHeader title="Email" />
        <p className="text-sm text-muted">Loading email…</p>
      </div>
    );
  }
  if (overview.status === "error") {
    return (
      <div className="space-y-4">
        <PageHeader title="Email" />
        {overview.message ? <p className="text-sm text-muted">{overview.message}</p> : <ErrorState what="Email" onRetry={loadOverview} />}
      </div>
    );
  }
  const { counts, summary, accounts, members, categories, me } = overview.data;
  const empty = accounts.length === 0;
  const problems = accountsWithProblems(accounts);

  return (
    <div className="space-y-4">
      <PageHeader title="Email" hint="Every business inbox in one place. What needs you, who has it, and what could be forgotten." />
      {notice ? (
        <p role="status" className="rounded-2xl border border-line px-3 py-2 text-sm">
          {notice}
        </p>
      ) : null}
      {problems.map((account) => (
        <p
          key={account.id}
          role="alert"
          className="flex items-start gap-2 rounded-2xl border border-dashed border-ink/50 bg-ink/5 px-3 py-2 text-sm"
        >
          <AlertTriangle size={16} className="mt-0.5 shrink-0" aria-hidden />
          <span>
            <strong>{account.label}</strong> ({account.address}) did not sync. {account.sync_error} Mail from this account may be out of
            date.
          </span>
        </p>
      ))}

      {!empty ? (
        <div role="tablist" aria-label="Email views" className="flex gap-2">
          {(["inbox", "analytics"] as const).map((view) => (
            <Button
              key={view}
              role="tab"
              aria-selected={analytics === (view === "analytics")}
              size="sm"
              variant={analytics === (view === "analytics") ? "default" : "outline"}
              onClick={() => showView(view)}
            >
              {view === "inbox" ? "Inbox" : "Analytics"}
            </Button>
          ))}
        </div>
      ) : null}

      {!empty && !analytics && !openId ? <MailConnectPanel accounts={accounts} onChanged={changed} /> : null}

      {!empty && analytics ? (
        <AnalyticsScreen onOpen={(id) => showView("inbox", id)} />
      ) : empty ? (
        <div className="space-y-3">
          <EmptyState
            title="No mail accounts yet"
            hint="Connect your Gmail or Outlook, or add fictional sample mail to see how the dashboard works."
          />
          <MailConnectPanel accounts={accounts} onChanged={changed} />
          <div className="flex justify-center">
            <Button onClick={loadSample}>Add sample mail</Button>
          </div>
        </div>
      ) : (
        <>
          <div className={cn("space-y-4", openId ? "hidden lg:block" : "")}>
            <Cards counts={counts} active={filters.list} onPick={(key) => go({ ...NO_FILTERS, list: key })} />
            <Summary summary={summary} onOpen={(id) => go(filters, id)} onRefresh={loadOverview} />
            <FilterBar
              filters={filters}
              typed={typed}
              onType={setTyped}
              accounts={accounts}
              categories={categories}
              members={members}
              onChange={(next) => go(next, openId)}
            />
          </div>
          <div className="grid gap-4 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
            <section aria-label="Conversations" className={cn("min-w-0", openId ? "hidden lg:block" : "")}>
              <h2 className="mb-2 text-sm font-medium">
                {LIST_TITLES[filters.list]}
                {list.status === "ready" ? ` (${list.data.length})` : ""}
              </h2>
              <ThreadList state={list} openId={openId} onOpen={(id) => go(filters, id)} onRetry={loadList} filtered={hasFilters(filters)} />
            </section>
            <section aria-label="Conversation" className={cn("glass-tile min-h-[20rem] rounded-3xl", openId ? "" : "hidden lg:block")}>
              {openId ? (
                <ThreadPane
                  key={openId}
                  threadId={openId}
                  members={members}
                  categories={categories}
                  myName={me.full_name}
                  onBack={() => go(filters, null)}
                  onChanged={changed}
                />
              ) : (
                <p className="p-6 text-sm text-muted">Pick a conversation to read it and reply, assign, snooze, or resolve.</p>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}

function hasFilters(filters: Filters): boolean {
  return Boolean(filters.q || filters.account || filters.category || filters.owner || filters.list !== "inbox");
}

function Cards({ counts, active, onPick }: { counts: Counts; active: ListKey; onPick: (key: ListKey) => void }) {
  return (
    <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5" aria-label="Dashboard">
      {CARDS.map((card) => {
        const total = counts[card.list === "workload" ? "workload" : (card.list as keyof Counts)];
        return (
          <li key={card.list}>
            <button
              type="button"
              onClick={() => onPick(card.list)}
              aria-pressed={active === card.list}
              className={cn(
                "glass-tile w-full rounded-2xl p-3 text-left transition-all hover:-translate-y-px",
                active === card.list ? "ring-2 ring-accent" : "",
              )}
            >
              <span className="block text-xs">{card.title}</span>
              <span className="block text-2xl font-semibold">{total}</span>
              <span className="block text-xs text-muted">
                {card.list === "workload" ? `${counts.unassigned} unassigned · ${counts.overdue} overdue` : card.hint}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

function Summary({ summary, onOpen, onRefresh }: { summary: Overview["summary"]; onOpen: (id: string) => void; onRefresh: () => void }) {
  return (
    <section aria-label="Daily summary" className="glass-tile rounded-2xl p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-medium">Daily summary · {sinceLabel(summary.since)}</h2>
        <Button size="sm" variant="ghost" onClick={onRefresh}>
          <RefreshCw size={14} aria-hidden /> Refresh
        </Button>
      </div>
      <p className="text-xs text-muted">"Fact" lines come from your mail. "Suggested" lines are advice for you to decide.</p>
      {summary.sections.length === 0 ? (
        <p className="mt-2 text-sm">Nothing needs you. You are caught up.</p>
      ) : (
        <div className="mt-2 grid gap-3 md:grid-cols-2">
          {summary.sections.map((section) => (
            <div key={section.title}>
              <h3 className="text-xs font-semibold uppercase tracking-wide">{section.title}</h3>
              <ul className="mt-1 space-y-1">
                {section.items.map((item) => (
                  <li key={`${item.kind}-${item.text}`} className="flex items-start gap-2 text-sm">
                    <Badge className="mt-0.5 shrink-0" tone={item.kind === "fact" ? "info" : "warn"}>
                      {item.kind === "fact" ? "Fact" : "Suggested"}
                    </Badge>
                    {item.thread_id ? (
                      <button
                        type="button"
                        className="text-left underline-offset-2 hover:underline"
                        onClick={() => onOpen(item.thread_id as string)}
                      >
                        {item.text}
                      </button>
                    ) : (
                      <span>{item.text}</span>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

type BarProps = {
  filters: Filters;
  typed: string;
  onType: (value: string) => void;
  accounts: Overview["accounts"];
  categories: string[];
  members: Overview["members"];
  onChange: (next: Filters) => void;
};

function FilterBar({ filters, typed, onType, accounts, categories, members, onChange }: BarProps) {
  const select = "rounded-xl border border-line bg-transparent px-2 py-1.5 text-sm";
  return (
    <div className="flex flex-wrap items-center gap-2" role="search">
      <label className="relative min-w-[12rem] flex-1">
        <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden />
        <input
          type="search"
          aria-label="Search email"
          placeholder="Search messages, senders, attachments"
          value={typed}
          onChange={(event) => onType(event.target.value)}
          className="w-full rounded-2xl border border-line bg-transparent py-2 pl-8 pr-3 text-sm"
        />
      </label>
      <select
        aria-label="Account"
        className={select}
        value={filters.account}
        onChange={(event) => onChange({ ...filters, account: event.target.value })}
      >
        <option value="">All accounts</option>
        {accounts.map((account) => (
          <option key={account.id} value={account.id}>
            {account.label}
          </option>
        ))}
      </select>
      <select
        aria-label="Category"
        className={select}
        value={filters.category}
        onChange={(event) => onChange({ ...filters, category: event.target.value })}
      >
        <option value="">All categories</option>
        {categories.map((category) => (
          <option key={category} value={category}>
            {category}
          </option>
        ))}
      </select>
      <select
        aria-label="Owner"
        className={select}
        value={filters.owner}
        onChange={(event) => onChange({ ...filters, owner: event.target.value })}
      >
        <option value="">Anyone</option>
        <option value="unassigned">Unassigned</option>
        {members.map((member) => (
          <option key={member.id} value={member.id}>
            {member.full_name}
          </option>
        ))}
      </select>
      <select
        aria-label="List"
        className={select}
        value={filters.list}
        onChange={(event) => onChange({ ...filters, list: event.target.value as ListKey })}
      >
        {(Object.keys(LIST_TITLES) as ListKey[]).map((key) => (
          <option key={key} value={key}>
            {LIST_TITLES[key]}
          </option>
        ))}
      </select>
      <select
        aria-label="Sort"
        className={select}
        value={filters.sort}
        onChange={(event) => onChange({ ...filters, sort: event.target.value as Filters["sort"] })}
      >
        <option value="priority">Sort by priority</option>
        <option value="date">Sort by date</option>
      </select>
      {hasFilters(filters) ? (
        <Button variant="ghost" size="sm" onClick={() => onChange(NO_FILTERS)}>
          Clear filters
        </Button>
      ) : null}
    </div>
  );
}

type ListProps = { state: Load<Thread[]>; openId: string | null; onOpen: (id: string) => void; onRetry: () => void; filtered: boolean };

function ThreadList({ state, openId, onOpen, onRetry, filtered }: ListProps) {
  if (state.status === "loading") return <p className="text-sm text-muted">Loading conversations…</p>;
  if (state.status === "error") return <ErrorState what="Conversations" onRetry={onRetry} />;
  if (state.data.length === 0) {
    return (
      <EmptyState
        title={filtered ? "Nothing matches" : "Inbox clear"}
        hint={filtered ? "Try a different list or clear the filters." : "No open conversations right now."}
      />
    );
  }
  return (
    <ul className="space-y-2">
      {state.data.map((thread) => (
        <li key={thread.id}>
          <button
            type="button"
            onClick={() => onOpen(thread.id)}
            aria-current={openId === thread.id}
            className={cn("glass-tile w-full rounded-2xl p-3 text-left", openId === thread.id ? "ring-2 ring-accent" : "")}
          >
            <span className="flex items-center justify-between gap-2">
              <span className="truncate text-sm font-semibold">{thread.contact_name || thread.contact_email}</span>
              <span className="shrink-0 text-xs text-muted">{age(thread.last_message_at)}</span>
            </span>
            <span className="block truncate text-sm">{thread.subject}</span>
            <span className="block text-xs">{thread.match ? thread.match : thread.summary}</span>
            <span className="mt-1.5 flex flex-wrap items-center gap-1.5">
              <Badge tone={priorityTone(thread.priority)}>{PRIORITY_LABEL[thread.priority]}</Badge>
              <Badge>{thread.account_label}</Badge>
              <Badge>{thread.owner_name ?? "Unassigned"}</Badge>
              {thread.match?.startsWith("Attachment") ? <Paperclip size={12} aria-hidden /> : null}
            </span>
            <span className="mt-1 block text-xs">
              <span className="font-medium">{thread.priority_reason ? `${thread.priority_reason} ` : ""}</span>
              Next: {thread.next_action}
              {thread.needs_reply ? ` Waiting ${waited(thread.last_message_at)}.` : ""}
              {thread.follow_up_at ? ` ${followUpLabel(thread.follow_up_at, thread.overdue)}.` : ""}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
