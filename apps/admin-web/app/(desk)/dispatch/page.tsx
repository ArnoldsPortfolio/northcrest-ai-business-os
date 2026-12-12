import { RecordList } from "@/components/record-list";

export default function DispatchPage() {
  return <RecordList title="Dispatch" path="/v1/appointments" empty="No visits on the board." />;
}
