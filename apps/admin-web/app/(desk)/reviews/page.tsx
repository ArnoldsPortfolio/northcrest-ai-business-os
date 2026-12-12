import { RecordList } from "@/components/record-list";

export default function ReviewsPage() {
  return <RecordList title="Reviews" path="/v1/reviews" empty="No ratings yet." />;
}
