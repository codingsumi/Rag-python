import type { DocumentStatus } from "@/lib/documents/constants";
import { cn } from "@/lib/utils";

const STYLES: Record<DocumentStatus, string> = {
  pending: "bg-amber-50 text-amber-800 ring-amber-200",
  processing: "bg-indigo-50 text-indigo-800 ring-indigo-200",
  completed: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  failed: "bg-red-50 text-red-800 ring-red-200",
};

const LABELS: Record<DocumentStatus, string> = {
  pending: "Pending",
  processing: "Processing",
  completed: "Completed",
  failed: "Failed",
};

export function DocumentStatusBadge({ status }: { status: DocumentStatus }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset",
        STYLES[status],
      )}
    >
      {status === "processing" ? (
        <span
          className="mr-1.5 size-1.5 animate-pulse rounded-full bg-indigo-500"
          aria-hidden
        />
      ) : null}
      {LABELS[status]}
    </span>
  );
}
