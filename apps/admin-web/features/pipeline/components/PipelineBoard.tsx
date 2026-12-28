"use client";

import { canUpdateJobStatus } from "@/features/jobs/access";
import { JobStatusChoices } from "@/features/jobs/components/JobStatusChoices";
import { useSession } from "@/features/shell/session-context";
import { TeamThreadPanel } from "@/features/team-channels/TeamThreadPanel";
import { api } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";
import { pipelineColumn } from "../labels";

type Job = { id: string; title: string; status: string; priority: string };

const columns = ["scheduled", "quoted", "en_route", "arrived", "completed", "in_progress", "paid", "lost"] as const;

/** The job board. Same columns, same status write, glass cards. */
export function PipelineBoard() {
  const { session } = useSession();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState("");
  const [picked, setPicked] = useState<Job | null>(null);
  const threads = session.features.teammates !== false;
  const load = useCallback(() => {
    api<{ items: Job[] }>("/v1/jobs")
      .then((data) => setJobs(data.items))
      .catch(() => setError("Could not load jobs."));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function choose(jobId: string, status: string) {
    setError("");
    try {
      await api(`/v1/jobs/${jobId}/status`, { method: "POST", body: JSON.stringify({ status }) });
      load();
    } catch {
      setError("Could not update that job.");
    }
  }

  return (
    <div>
      <h1 className="display mb-4 text-3xl sm:text-4xl">Pipeline</h1>
      {error ? <p className="mb-3 text-sm">{error}</p> : null}
      <div className="overflow-x-auto">
        <div className="grid min-w-[64rem] grid-cols-4 gap-3 2xl:min-w-0">
          {columns.map((status) => (
            <section key={status} className="glass-tile rounded-3xl p-3">
              <h2 className="mb-2 text-sm font-medium">{pipelineColumn(status)}</h2>
              {jobs
                .filter((job) => job.status === status)
                .map((job) => (
                  <article key={job.id} className="glass-tile mb-2 rounded-2xl p-3 text-sm">
                    {job.title}
                    {threads ? (
                      <button type="button" className="mt-2 block min-h-10 text-xs text-accent" onClick={() => setPicked(job)}>
                        Team thread
                      </button>
                    ) : null}
                    {canUpdateJobStatus(session.role) ? <JobStatusChoices jobId={job.id} onChoose={choose} /> : null}
                  </article>
                ))}
            </section>
          ))}
        </div>
      </div>
      {threads && picked ? <TeamThreadPanel entityType="job" entityId={picked.id} title={picked.title} /> : null}
    </div>
  );
}
