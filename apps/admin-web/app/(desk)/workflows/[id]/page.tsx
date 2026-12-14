import { WorkflowEditor } from "@/features/workflows/components/WorkflowEditor";

export default async function WorkflowEditorPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <WorkflowEditor workflowId={id} />;
}
