import { RecordList } from "@/components/record-list";

export default function InvoicesPage() {
  return <RecordList title="Invoices" path="/v1/invoices" empty="No invoices." />;
}
