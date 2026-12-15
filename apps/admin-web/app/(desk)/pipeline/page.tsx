"use client";

import { canUpdateJobStatus } from "@/features/jobs/access";
import { JobStatusChoices } from "@/features/jobs/components/JobStatusChoices";
import { pipelineColumn } from "@/features/pipeline/labels";
import { useSession } from "@/features/shell/session-context";
import { api } from "@/lib/api";
import { useCallback, useEffect, useState } from "react";

type Job = { id: string; title: string; status: string; priority: string };

const columns = ["scheduled", "quoted", "en_route", "arrived", "completed", "in_progress", "paid", "lost"] as const;

export default function PipelinePage() {
  const { session } = useSession();
  const [jobs, setJobs] = useState<Job[]>([]);
  const [error, setError] = useState("");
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
            <section key={status} className="rounded-3xl border border-line bg-[var(--card)] p-3">
              <h2 className="mb-2 text-sm font-medium">{pipelineColumn(status)}</h2>
              {jobs
                .filter((job) => job.status === status)
                .map((job) => (
                  <article key={job.id} className="mb-2 rounded-2xl border border-line p-3 text-sm">
                    {job.title}
                    {canUpdateJobStatus(session.role) ? <JobStatusChoices jobId={job.id} onChoose={choose} /> : null}
                  </article>
                ))}
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}
