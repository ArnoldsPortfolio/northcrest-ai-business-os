/** Display names for pipeline columns. The stored status value stays unchanged. */

const COLUMNS: Record<string, string> = {
  scheduled: "Scheduled",
  quoted: "Quoted",
  en_route: "On the way",
  arrived: "Arrived",
  completed: "Finished",
  in_progress: "In progress",
  paid: "Paid",
  lost: "Lost",
};

export function pipelineColumn(status: string): string {
  return COLUMNS[status] ?? status;
}
