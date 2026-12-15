import { WorkflowEditor } from "@/features/workflows/components/WorkflowEditor";

export default async function WorkflowEditorPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ focus?: string | string[] }>;
}) {
  const { id } = await params;
  const query = await searchParams;
  const raw = query.focus;
  const focus = Array.isArray(raw) ? (raw[0] ?? "") : (raw ?? "");
  return <WorkflowEditor workflowId={id} focus={focus} />;
}
