"use client";

import { pipelineColumn } from "@/features/pipeline/labels";
import { api } from "@/lib/api";
import { useEffect, useState } from "react";

type Job = { id: string; title: string; status: string; priority: string };

const columns = ["scheduled", "quoted", "in_progress", "paid", "lost"];

export default function PipelinePage() {
  const [jobs, setJobs] = useState<Job[]>([]);

  useEffect(() => {
    api<{ items: Job[] }>("/v1/jobs").then((data) => setJobs(data.items));
  }, []);

  return (
    <div>
      <h1 className="display mb-4 text-3xl sm:text-4xl">Pipeline</h1>
      <div className="overflow-x-auto">
        <div className="grid min-w-[52rem] grid-cols-5 gap-3 xl:min-w-0">
          {columns.map((status) => (
            <section key={status} className="rounded-3xl border border-line bg-[var(--card)] p-3">
              <h2 className="mb-2 text-sm font-medium">{pipelineColumn(status)}</h2>
              {jobs
                .filter((job) => job.status === status)
                .map((job) => (
                  <article key={job.id} className="mb-2 rounded-2xl border border-line p-3 text-sm">
                    {job.title}
                  </article>
                ))}
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}
