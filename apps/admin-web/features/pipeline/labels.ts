/** Display names for pipeline columns. The stored status value stays unchanged. */

const COLUMNS: Record<string, string> = {
  scheduled: "Scheduled",
  quoted: "Quoted",
  in_progress: "In progress",
  paid: "Paid",
  lost: "Lost",
};

export function pipelineColumn(status: string): string {
  return COLUMNS[status] ?? status;
}
