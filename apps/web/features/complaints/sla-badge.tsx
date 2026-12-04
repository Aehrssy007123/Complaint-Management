import type { ComplaintStatus } from "@/lib/api-client";

function formatDurationHours(absHours: number): string {
  if (absHours < 1) {
    const mins = Math.max(1, Math.round(absHours * 60));
    return `${mins}m`;
  }
  if (absHours < 24) {
    return `${Math.round(absHours)}h`;
  }
  const days = Math.floor(absHours / 24);
  const remHours = Math.round(absHours % 24);
  return remHours > 0 ? `${days}d ${remHours}h` : `${days}d`;
}

export function SlaBadge({
  slaDueAt,
  status,
  resolvedAt,
}: {
  slaDueAt: string | null | undefined;
  status: ComplaintStatus;
  resolvedAt?: string | null;
}) {
  if (!slaDueAt) {
    return <span className="text-xs text-neutral-400">-</span>;
  }

  const dueMs = new Date(slaDueAt).getTime();
  if (Number.isNaN(dueMs)) {
    return <span className="text-xs text-neutral-400">-</span>;
  }

  if (status === "resolved") {
    const resolvedMs = resolvedAt ? new Date(resolvedAt).getTime() : Date.now();
    const onTime = resolvedMs <= dueMs;
    return (
      <span
        className={
          onTime
            ? "inline-flex items-center rounded border border-neutral-200 bg-neutral-50 px-2 py-0.5 text-[11px] font-medium text-accent dark:border-neutral-800 dark:bg-neutral-900"
            : "inline-flex items-center rounded border border-neutral-200 bg-neutral-50 px-2 py-0.5 text-[11px] font-medium text-neutral-600 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-400"
        }
      >
        {onTime ? "Met SLA" : "Resolved late"}
      </span>
    );
  }

  const diffHours = (dueMs - Date.now()) / (1000 * 60 * 60);
  if (diffHours < 0) {
    return (
      <span className="inline-flex items-center rounded border border-red-200 bg-red-50 px-2 py-0.5 text-[11px] font-medium text-red-700 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-400">
        Overdue ({formatDurationHours(Math.abs(diffHours))})
      </span>
    );
  }

  return (
    <span className="inline-flex items-center rounded border border-neutral-200 bg-white px-2 py-0.5 text-[11px] font-medium text-neutral-700 dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-300">
      SLA: {formatDurationHours(diffHours)} left
    </span>
  );
}
