import { Button } from "@/components/ui/button";
import { AlertTriangle, Inbox } from "lucide-react";

export function EmptyState({ title, hint }: { title: string; hint: string }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-line px-6 py-10 text-center">
      <Inbox size={20} className="text-muted" aria-hidden />
      <p className="text-sm font-medium">{title}</p>
      <p className="max-w-sm text-xs text-muted">{hint}</p>
    </div>
  );
}

export function ErrorState({ what, onRetry }: { what: string; onRetry: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-3 rounded-2xl border border-ink/30 bg-ink/5 px-6 py-10 text-center">
      <AlertTriangle size={20} className="text-ink" aria-hidden />
      <p className="text-sm font-medium">{what} could not load.</p>
      <p className="max-w-sm text-xs text-muted">The desk could not reach the API. Nothing was changed.</p>
      <Button variant="outline" size="sm" onClick={onRetry}>
        Try again
      </Button>
    </div>
  );
}
