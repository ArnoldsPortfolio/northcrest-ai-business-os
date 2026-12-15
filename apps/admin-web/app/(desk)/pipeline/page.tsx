import { redirect } from "next/navigation";

export default function PipelinePage() {
  redirect("/sales?view=pipeline");
}
