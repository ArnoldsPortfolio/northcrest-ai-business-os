"use client";

import { JoinDesk } from "@/features/team/components/JoinDesk";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

function JoinForm() {
  const params = useSearchParams();
  return <JoinDesk token={params.get("token") ?? ""} />;
}

export default function JoinPage() {
  return (
    <Suspense fallback={<p className="p-8 text-sm">Loading the invitation.</p>}>
      <JoinForm />
    </Suspense>
  );
}
