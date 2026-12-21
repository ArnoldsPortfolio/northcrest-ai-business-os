import { SmsPolicyMissing, SmsPolicyScreen } from "@/features/phone-sms/SmsPolicyScreen";
import type { PolicyPage } from "@/features/phone-sms/types";

export const metadata = { title: "SMS opt-in and privacy" };

async function loadPolicy(slug: string): Promise<PolicyPage | null> {
  const apiUrl = process.env.API_URL || "http://127.0.0.1:8000";
  const response = await fetch(`${apiUrl}/v1/sms-policy/${encodeURIComponent(slug)}`, { cache: "no-store" });
  if (!response.ok) return null;
  return (await response.json()) as PolicyPage;
}

export default async function SmsPolicyPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const page = await loadPolicy(slug);
  if (!page) return <SmsPolicyMissing />;
  return <SmsPolicyScreen page={page} />;
}
