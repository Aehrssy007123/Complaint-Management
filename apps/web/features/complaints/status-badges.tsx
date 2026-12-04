import type {
  ComplaintPriority,
  ComplaintStatus,
  ProcessingState,
} from "@/lib/api-client";

const priorityDot: Record<ComplaintPriority, string> = {
  High: "bg-red-600",
  Medium: "bg-amber-500",
  Low: "bg-neutral-400",
};

const statusDot: Record<ComplaintStatus, string> = {
  pending: "bg-amber-500",
  in_progress: "bg-neutral-700 dark:bg-neutral-300",
  resolved: "bg-accent",
};

const statusLabel: Record<ComplaintStatus, string> = {
  pending: "Pending",
  in_progress: "In progress",
  resolved: "Resolved",
};

const processingLabel: Record<ProcessingState, string> = {
  uploaded: "Queued",
  transcribing: "Transcribing...",
  analyzing: "Analyzing...",
  done: "Done",
  failed: "Failed",
};

export function PriorityBadge({ priority }: { priority: ComplaintPriority | null | undefined }) {
  if (!priority) {
    return <span className="text-xs text-neutral-400">-</span>;
  }
  return (
    <span className="inline-flex items-center gap-1.5 rounded border border-neutral-200 bg-white px-2 py-0.5 text-xs font-medium text-neutral-800 dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-200">
      <span className={`h-1.5 w-1.5 rounded-full ${priorityDot[priority]}`} aria-hidden="true" />
      {priority}
    </span>
  );
}

export function StatusBadge({ status }: { status: ComplaintStatus }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-neutral-700 dark:text-neutral-300">
      <span className={`h-1.5 w-1.5 rounded-full ${statusDot[status]}`} aria-hidden="true" />
      {statusLabel[status]}
    </span>
  );
}

export function ProcessingBadge({ state }: { state: ProcessingState }) {
  const isError = state === "failed";
  const isInFlight = state === "uploaded" || state === "transcribing" || state === "analyzing";
  return (
    <span
      className={
        isError
          ? "inline-flex items-center rounded border border-red-200 bg-red-50 px-1.5 py-0.5 text-[11px] font-medium text-red-700 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-400"
          : isInFlight
            ? "inline-flex items-center rounded border border-neutral-200 bg-neutral-100 px-1.5 py-0.5 text-[11px] font-medium text-neutral-700 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-300"
            : "inline-flex items-center rounded border border-neutral-200 bg-white px-1.5 py-0.5 text-[11px] font-medium text-neutral-600 dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-400"
      }
    >
      {processingLabel[state]}
    </span>
  );
}
