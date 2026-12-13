import { redirect } from "next/navigation";

export default function AssistantPage() {
  redirect("/agents?agent=personal-assistant");
}
