"use client";

import { Button } from "@/components/ui/button";
import { type PolicyDocumentRow, type VerdictRow, canGovern, documentsInPriority, verdictLines } from "@/features/governance/view-models";
import { useSession } from "@/features/shell/session-context";
import { api } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";

type Desk = {
  version: number;
  documents: PolicyDocumentRow[];
  terms: { id: string; term: string; status: string; proposed_by: string }[];
  lessons: { id: string; summary: string; proposed_rule: string; status: string; policy_version: number }[];
  violations: { id: string; reporter_agent: string; subject_agent: string; summary: string; status: string }[];
  quarantine: { id: string; source: string; threat_class: string; excerpt: string; status: string }[];
  alerts: { id: string; kind: string; summary: string; status: string }[];
  verdicts: VerdictRow[];
  controls: {
    killed: boolean;
    kill_reason: string;
    monthly_cost_cap: string;
    month_spend: string;
    agents: { agent_key: string; killed: boolean; reason: string }[];
  };
};

export function GovernancePanel() {
  const { session } = useSession();
  const [desk, setDesk] = useState<Desk | null>(null);
  const [error, setError] = useState("");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [kind, setKind] = useState("sop");
  const [term, setTerm] = useState("");
  const [cap, setCap] = useState("");

  const load = useCallback(() => {
    if (!canGovern(session.role)) return;
    api<Desk>("/v1/governance/desk")
      .then((row) => {
        setDesk(row);
        setCap(row.controls.monthly_cost_cap);
        setError("");
      })
      .catch((exc: Error) => setError(exc.message));
  }, [session.role]);

  useEffect(() => {
    load();
  }, [load]);

  if (!canGovern(session.role)) {
    return <p className="text-sm text-muted">Only the owner can change governing policy.</p>;
  }

  return (
    <div className="space-y-6">
      <header>
        <h2 className="text-xl">Governing policy</h2>
        <p className="text-sm text-muted">Version {desk?.version ?? "…"}. Agents use this version and cannot loosen it.</p>
      </header>
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
      <PolicyForm
        kind={kind}
        title={title}
        body={body}
        onKind={setKind}
        onTitle={setTitle}
        onBody={setBody}
        onSubmit={() =>
          post("/v1/governance/policies", { kind, title, body }).then(() => {
            setTitle("");
            setBody("");
            load();
          })
        }
      />
      <DocumentList documents={desk?.documents ?? []} />
      <TermList
        terms={desk?.terms ?? []}
        draft={term}
        onDraft={setTerm}
        onAdd={() =>
          post("/v1/governance/terms", { term }).then(() => {
            setTerm("");
            load();
          })
        }
        onRefresh={load}
      />
      <LessonList lessons={desk?.lessons ?? []} onRefresh={load} />
      <Queue
        title="Violations"
        rows={(desk?.violations ?? []).map((row) => `${row.reporter_agent} flagged ${row.subject_agent}: ${row.summary}`)}
      />
      <QuarantineList rows={desk?.quarantine ?? []} onRefresh={load} />
      <Queue title="Owner alerts" rows={(desk?.alerts ?? []).map((row) => `${row.kind}: ${row.summary}`)} />
      <Queue title="Verifier trace" rows={verdictLines(desk?.verdicts ?? [])} />
      <Controls desk={desk} cap={cap} onCap={setCap} onRefresh={load} />
    </div>
  );
}

function PolicyForm(props: {
  kind: string;
  title: string;
  body: string;
  onKind: (value: string) => void;
  onTitle: (value: string) => void;
  onBody: (value: string) => void;
  onSubmit: () => void;
}) {
  return (
    <form
      className="space-y-2 rounded-3xl border border-line glass-card p-4"
      onSubmit={(event) => {
        event.preventDefault();
        props.onSubmit();
      }}
    >
      <h3 className="text-sm font-medium">Add an SOP or a policy</h3>
      <select
        aria-label="Kind"
        className="w-full rounded-xl border border-line bg-transparent p-2 text-sm"
        value={props.kind}
        onChange={(event) => props.onKind(event.target.value)}
      >
        <option value="sop">SOP</option>
        <option value="policy">Policy</option>
      </select>
      <input
        className="w-full rounded-xl border border-line bg-transparent p-2 text-sm"
        aria-label="Title"
        placeholder="Title"
        value={props.title}
        onChange={(event) => props.onTitle(event.target.value)}
      />
      <textarea
        className="min-h-24 w-full rounded-xl border border-line bg-transparent p-2 text-sm"
        aria-label="Rule text"
        placeholder="Rule text"
        value={props.body}
        onChange={(event) => props.onBody(event.target.value)}
      />
      <Button type="submit">Save as a new version</Button>
    </form>
  );
}

function DocumentList({ documents }: { documents: PolicyDocumentRow[] }) {
  const ordered = documentsInPriority(documents);
  return (
    <ul className="space-y-2 text-sm">
      {ordered.map((row) => (
        <li key={`${row.priority}-${row.title}`} className="rounded-2xl border border-line p-3">
          <p className="font-medium">
            {row.priority}. {row.title}
          </p>
          <p className="text-muted">
            {row.kind}
            {row.agent_key ? ` · ${row.agent_key}` : ""}
          </p>
        </li>
      ))}
    </ul>
  );
}

function TermList(props: {
  terms: { id: string; term: string; status: string; proposed_by: string }[];
  draft: string;
  onDraft: (value: string) => void;
  onAdd: () => void;
  onRefresh: () => void;
}) {
  return (
    <section className="space-y-2">
      <h3 className="text-sm font-medium">Banned terms</h3>
      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          props.onAdd();
        }}
      >
        <input
          className="flex-1 rounded-xl border border-line bg-transparent p-2 text-sm"
          value={props.draft}
          onChange={(event) => props.onDraft(event.target.value)}
          aria-label="Term"
          placeholder="Term"
        />
        <Button type="submit" variant="outline">
          Add
        </Button>
      </form>
      <ul className="space-y-2 text-sm">
        {props.terms.map((row) => (
          <li key={row.id} className="flex items-center justify-between gap-2 rounded-2xl border border-line p-3">
            <span>
              {row.term} · {row.status} · {row.proposed_by}
            </span>
            {row.status === "pending" ? (
              <span className="flex gap-2">
                <Button type="button" size="sm" onClick={() => post(`/v1/governance/terms/${row.id}/approve`, {}).then(props.onRefresh)}>
                  Approve
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => post(`/v1/governance/terms/${row.id}/reject`, {}).then(props.onRefresh)}
                >
                  Reject
                </Button>
              </span>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

function LessonList(props: {
  lessons: { id: string; summary: string; proposed_rule: string; status: string; policy_version: number }[];
  onRefresh: () => void;
}) {
  return (
    <section className="space-y-2">
      <h3 className="text-sm font-medium">Lessons</h3>
      <ul className="space-y-2 text-sm">
        {props.lessons.map((row) => (
          <li key={row.id} className="rounded-2xl border border-line p-3">
            <p>{row.proposed_rule}</p>
            <p className="text-muted">
              {row.status}
              {row.policy_version ? ` · version ${row.policy_version}` : ""}
            </p>
            {row.status === "pending" ? (
              <div className="mt-2 flex gap-2">
                <Button type="button" size="sm" onClick={() => post(`/v1/governance/lessons/${row.id}/approve`, {}).then(props.onRefresh)}>
                  Approve
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => post(`/v1/governance/lessons/${row.id}/reject`, {}).then(props.onRefresh)}
                >
                  Reject
                </Button>
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

function QuarantineList(props: {
  rows: { id: string; source: string; threat_class: string; excerpt: string; status: string }[];
  onRefresh: () => void;
}) {
  return (
    <section className="space-y-2">
      <h3 className="text-sm font-medium">Quarantine</h3>
      <ul className="space-y-2 text-sm">
        {props.rows.map((row) => (
          <li key={row.id} className="rounded-2xl border border-line p-3">
            <p>
              {row.threat_class} · {row.source} · {row.status}
            </p>
            <p className="text-muted">{row.excerpt}</p>
            {row.status === "held" ? (
              <div className="mt-2 flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  onClick={() => post(`/v1/governance/quarantine/${row.id}/release`, {}).then(props.onRefresh)}
                >
                  Release
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => post(`/v1/governance/quarantine/${row.id}/discard`, {}).then(props.onRefresh)}
                >
                  Discard
                </Button>
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Queue({ title, rows }: { title: string; rows: string[] }) {
  return (
    <section className="space-y-2">
      <h3 className="text-sm font-medium">{title}</h3>
      {rows.length === 0 ? <p className="text-sm text-muted">None.</p> : null}
      <ul className="space-y-1 text-sm">
        {rows.map((row) => (
          <li key={row} className="rounded-2xl border border-line p-3">
            {row}
          </li>
        ))}
      </ul>
    </section>
  );
}

function Controls(props: { desk: Desk | null; cap: string; onCap: (value: string) => void; onRefresh: () => void }) {
  const controls = props.desk?.controls;
  return (
    <section className="space-y-3 rounded-3xl border border-line p-4">
      <h3 className="text-sm font-medium">Kill switch and cost cap</h3>
      <p className="text-sm">
        Spend this month {controls?.month_spend ?? "0"} of {controls?.monthly_cost_cap ?? "100"}. Company stop{" "}
        {controls?.killed ? "on" : "off"}.
      </p>
      <div className="flex gap-2">
        <Button
          type="button"
          variant="outline"
          onClick={() => post("/v1/governance/controls/tenant-kill", { killed: true, reason: "owner stop" }).then(props.onRefresh)}
        >
          Stop the whole company
        </Button>
        <Button
          type="button"
          variant="outline"
          onClick={() => post("/v1/governance/controls/tenant-kill", { killed: false, reason: "" }).then(props.onRefresh)}
        >
          Clear company stop
        </Button>
      </div>
      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          post("/v1/governance/controls/cost-cap", { amount: props.cap }).then(props.onRefresh);
        }}
      >
        <input
          aria-label="Monthly cap"
          className="w-32 rounded-xl border border-line bg-transparent p-2 text-sm"
          value={props.cap}
          onChange={(event) => props.onCap(event.target.value)}
        />
        <Button type="submit" variant="outline">
          Set monthly cap
        </Button>
      </form>
      <ul className="space-y-1 text-sm">
        {(controls?.agents ?? []).map((row) => (
          <li key={row.agent_key} className="flex items-center justify-between gap-2">
            <span>
              {row.agent_key} · {row.killed ? "stopped" : "running"}
            </span>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() =>
                post("/v1/governance/controls/agent-kill", {
                  agent_key: row.agent_key,
                  killed: !row.killed,
                  reason: row.killed ? "" : "owner stop",
                }).then(props.onRefresh)
              }
            >
              {row.killed ? "Clear" : "Stop"}
            </Button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function post(path: string, body: object) {
  return api(path, { method: "POST", body: JSON.stringify(body) });
}
