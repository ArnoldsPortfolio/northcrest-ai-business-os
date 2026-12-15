"use client";

import { JOB_STATUS_CHOICES } from "@/features/jobs/access";

export function JobStatusChoices({
  jobId,
  onChoose,
}: {
  jobId: string;
  onChoose: (jobId: string, status: string) => void;
}) {
  return (
    <div data-job-status={jobId} className="mt-2 flex flex-wrap gap-2">
      {JOB_STATUS_CHOICES.map((choice) => (
        <button
          key={choice.id}
          type="button"
          className="rounded-full border border-line px-2 py-1 text-xs"
          onClick={() => onChoose(jobId, choice.id)}
        >
          {choice.label}
        </button>
      ))}
    </div>
  );
}
