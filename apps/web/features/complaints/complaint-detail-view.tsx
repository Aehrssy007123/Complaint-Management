"use client";

import * as React from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Check, Copy, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/providers";
import {
  ApiError,
  apiClient,
  type ComplaintStatus,
} from "@/lib/api-client";
import { AnalysisEditor } from "./analysis-editor";
import { AudioTranscriptPlayer } from "./audio-transcript-player";
import { SlaBadge } from "./sla-badge";
import { ProcessingBadge, StatusBadge } from "./status-badges";

function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "-";
  return d.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function ComplaintDetailView({ complaintId }: { complaintId: string }) {
  const { pushToast } = useToast();
  const queryClient = useQueryClient();
  const [copiedReply, setCopiedReply] = React.useState(false);

  const detailQuery = useQuery({
    queryKey: ["complaints", "detail", complaintId],
    queryFn: () => apiClient.getComplaintDetail(complaintId),
  });

  const historyQuery = useQuery({
    queryKey: ["complaints", "history", complaintId],
    queryFn: () => apiClient.getComplaintHistory(complaintId),
  });

  const similarQuery = useQuery({
    queryKey: ["complaints", "similar", complaintId],
    queryFn: () => apiClient.getSimilarComplaints(complaintId),
  });

  const productsQuery = useQuery({
    queryKey: ["products"],
    queryFn: () => apiClient.listProducts(),
  });

  const statusMutation = useMutation({
    mutationFn: (nextStatus: ComplaintStatus) =>
      apiClient.updateComplaintStatus(complaintId, nextStatus),
    onSuccess: (updated) => {
      queryClient.setQueryData(["complaints", "detail", complaintId], updated);
      void queryClient.invalidateQueries({ queryKey: ["complaints", "history", complaintId] });
      void queryClient.invalidateQueries({ queryKey: ["complaints", "list"] });
      void queryClient.invalidateQueries({ queryKey: ["complaints", "grouped"] });
      pushToast(`Status updated to ${updated.status.replace("_", " ")}.`);
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to update status.";
      pushToast(msg, "error");
    },
  });

  const retryMutation = useMutation({
    mutationFn: () => apiClient.retryComplaint(complaintId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["complaints", "detail", complaintId] });
      void queryClient.invalidateQueries({ queryKey: ["complaints", "list"] });
      pushToast("Complaint re-queued for processing.");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Retry request failed.";
      pushToast(msg, "error");
    },
  });

  async function handleCopyReply(text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedReply(true);
      pushToast("Suggested reply copied.");
      window.setTimeout(() => setCopiedReply(false), 2000);
    } catch {
      pushToast("Clipboard access unavailable.", "error");
    }
  }

  if (detailQuery.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-6 w-36" />
        <div className="grid gap-6 lg:grid-cols-12">
          <Skeleton className="h-96 lg:col-span-6" />
          <Skeleton className="h-96 lg:col-span-6" />
        </div>
      </div>
    );
  }

  if (detailQuery.isError || !detailQuery.data) {
    return (
      <div className="space-y-4">
        <Link
          href="/complaints"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-neutral-600 hover:underline dark:text-neutral-400"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Complaints
        </Link>
        <div
          role="alert"
          className="rounded-md border border-red-200 bg-red-50 p-4 text-xs text-red-700 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-400"
        >
          Complaint could not be loaded.
        </div>
      </div>
    );
  }

  const complaint = detailQuery.data;
  const isInFlight =
    complaint.processing_state === "uploaded" ||
    complaint.processing_state === "transcribing" ||
    complaint.processing_state === "analyzing";

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <Link
            href="/complaints"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-neutral-600 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-neutral-100"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Complaints
          </Link>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-lg font-semibold text-neutral-900 dark:text-neutral-100">
              {complaint.product || complaint.original_filename}
            </h1>
            <ProcessingBadge state={complaint.processing_state} />
            <SlaBadge
              slaDueAt={complaint.sla_due_at}
              status={complaint.status}
              resolvedAt={complaint.resolved_at}
            />
          </div>
          <p className="font-mono text-[11px] text-neutral-500">{complaint.id}</p>
        </div>

        {complaint.processing_state === "failed" ? (
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={retryMutation.isPending}
            onClick={() => retryMutation.mutate()}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            {retryMutation.isPending ? "Retrying..." : "Retry processing"}
          </Button>
        ) : null}
      </div>

      {isInFlight ? (
        <div
          role="status"
          className="rounded-md border border-neutral-200 bg-white px-4 py-3 text-xs text-neutral-700 dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-300"
        >
          {complaint.processing_state === "transcribing"
            ? "Transcribing audio locally..."
            : complaint.processing_state === "analyzing"
              ? "Analyzing transcript..."
              : "Queued for processing..."}
        </div>
      ) : null}

      {complaint.processing_state === "failed" && complaint.error_message ? (
        <div
          role="alert"
          className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-400"
        >
          Processing failed: {complaint.error_message}
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left Column: Audio Waveform + Interactive Transcript + Caller Metadata */}
        <div className="space-y-4 lg:col-span-6">
          <AudioTranscriptPlayer complaint={complaint} />

          <section className="rounded-md border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-950">
            <h2 className="mb-3 text-sm font-semibold text-neutral-900 dark:text-neutral-100">
              Caller &amp; Pipeline Metadata
            </h2>
            <dl className="divide-y divide-neutral-100 text-xs dark:divide-neutral-900">
              <div className="flex justify-between py-2">
                <dt className="text-neutral-500">Customer name</dt>
                <dd className="text-neutral-900 dark:text-neutral-100">
                  {complaint.customer_name || "-"}
                </dd>
              </div>
              <div className="flex justify-between py-2">
                <dt className="text-neutral-500">Customer phone</dt>
                <dd className="font-mono text-neutral-900 dark:text-neutral-100">
                  {complaint.customer_phone || "-"}
                </dd>
              </div>
              <div className="flex justify-between py-2">
                <dt className="text-neutral-500">Submitted</dt>
                <dd className="text-neutral-900 dark:text-neutral-100">
                  {formatTimestamp(complaint.created_at)}
                </dd>
              </div>
              <div className="flex justify-between py-2">
                <dt className="text-neutral-500">STT / LLM / Prompt</dt>
                <dd className="font-mono text-[11px] text-neutral-600 dark:text-neutral-400">
                  {[complaint.stt_model, complaint.llm_model, complaint.prompt_version]
                    .filter(Boolean)
                    .join(" · ") || "-"}
                </dd>
              </div>
            </dl>
          </section>
        </div>

        {/* Right Column: Status, Editable Analysis, Suggested Reply, History */}
        <div className="space-y-4 lg:col-span-6">
          <section className="rounded-md border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-950">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-xs font-medium text-neutral-500">Operational status</p>
                <div className="mt-1 flex items-center gap-3">
                  <StatusBadge status={complaint.status} />
                  {complaint.sla_due_at ? (
                    <span className="text-xs text-neutral-500">
                      Due {formatTimestamp(complaint.sla_due_at)}
                    </span>
                  ) : null}
                </div>
              </div>

              <Select
                aria-label="Update complaint status"
                value={complaint.status}
                disabled={statusMutation.isPending}
                onChange={(e) => statusMutation.mutate(e.target.value as ComplaintStatus)}
              >
                <option value="pending">Pending</option>
                <option value="in_progress">In progress</option>
                <option value="resolved">Resolved</option>
              </Select>
            </div>
          </section>

          <AnalysisEditor
            complaint={complaint}
            products={productsQuery.data?.products ?? []}
          />

          {complaint.suggested_reply ? (
            <section className="rounded-md border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-950">
              <div className="mb-2 flex items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
                  Suggested reply
                </h2>
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => handleCopyReply(complaint.suggested_reply ?? "")}
                >
                  {copiedReply ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-accent" />
                      Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" />
                      Copy
                    </>
                  )}
                </Button>
              </div>
              <p className="whitespace-pre-wrap text-sm leading-relaxed text-neutral-800 dark:text-neutral-200">
                {complaint.suggested_reply}
              </p>
            </section>
          ) : null}

          <section className="rounded-md border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-950">
            <h2 className="mb-3 text-sm font-semibold text-neutral-900 dark:text-neutral-100">
              Status &amp; Correction History
            </h2>

            {historyQuery.isLoading ? (
              <Skeleton className="h-16 w-full" />
            ) : (
              <div className="space-y-3 text-xs">
                {(historyQuery.data?.status_history ?? []).map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center justify-between border-b border-neutral-100 pb-2 last:border-b-0 last:pb-0 dark:border-neutral-900"
                  >
                    <span className="text-neutral-800 dark:text-neutral-200">
                      Status:{" "}
                      <span className="font-medium">
                        {item.from_status ? `${item.from_status} → ` : ""}
                        {item.to_status}
                      </span>
                    </span>
                    <span className="text-neutral-500">
                      {formatTimestamp(item.changed_at)}
                    </span>
                  </div>
                ))}

                {(historyQuery.data?.audit_log ?? []).map((entry) => (
                  <div
                    key={entry.id}
                    className="flex items-start justify-between gap-2 border-b border-neutral-100 pb-2 last:border-b-0 last:pb-0 dark:border-neutral-900"
                  >
                    <div className="text-neutral-700 dark:text-neutral-300">
                      <span className="font-medium">Admin correction:</span>{" "}
                      {Object.keys(entry.changes).join(", ")}
                    </div>
                    <span className="shrink-0 text-neutral-500">
                      {formatTimestamp(entry.created_at)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="rounded-md border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-950">
            <h2 className="mb-3 text-sm font-semibold text-neutral-900 dark:text-neutral-100">
              Similar complaints
            </h2>
            {similarQuery.isLoading ? (
              <Skeleton className="h-14 w-full" />
            ) : (similarQuery.data?.items ?? []).length === 0 ? (
              <p className="text-xs text-neutral-500">
                No similar complaints found within the active lookback window.
              </p>
            ) : (
              <ul className="divide-y divide-neutral-100 text-xs dark:divide-neutral-900">
                {(similarQuery.data?.items ?? []).map((sim) => (
                  <li key={sim.id} className="flex items-center justify-between gap-3 py-2">
                    <div className="min-w-0 flex-1">
                      <Link
                        href={`/complaints/${sim.id}`}
                        className="line-clamp-1 font-medium text-neutral-800 hover:text-accent hover:underline dark:text-neutral-200"
                      >
                        {sim.summary || sim.original_filename}
                      </Link>
                      <p className="text-[11px] text-neutral-500">
                        {sim.product ?? "Unknown"} · {sim.category ?? "Uncategorized"}
                      </p>
                    </div>
                    <span className="shrink-0 rounded border border-neutral-200 px-1.5 py-0.5 font-mono text-[11px] text-neutral-600 dark:border-neutral-800 dark:text-neutral-400">
                      {Math.round(sim.similarity_score * 100)}% match
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
