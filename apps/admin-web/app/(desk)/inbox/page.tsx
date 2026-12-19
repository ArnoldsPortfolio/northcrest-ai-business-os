import { redirect } from "next/navigation";

/** The old lead inbox is gone. Leads live in Sales and on Home, and mail lives in Email. */
export default function InboxPage() {
  redirect("/mail");
}
