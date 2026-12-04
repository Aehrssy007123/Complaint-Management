"use client";

import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { useToast } from "@/components/providers";
import {
  ApiError,
  apiClient,
  type AnalysisCorrectionRequest,
  type ComplaintCategory,
  type ComplaintDetailResponse,
  type ComplaintPriority,
  type ComplaintSentiment,
  type ProductItem,
} from "@/lib/api-client";

const CATEGORIES: ComplaintCategory[] = [
  "Late Delivery",
  "Product Bug",
  "Manufacturing Issue",
  "Invoice Issue",
  "Assembling Issue",
];
const PRIORITIES: ComplaintPriority[] = ["High", "Medium", "Low"];
const SENTIMENTS: ComplaintSentiment[] = ["Angry", "Frustrated", "Neutral", "Satisfied"];

export function AnalysisEditor({
  complaint,
  products,
}: {
  complaint: ComplaintDetailResponse;
  products: ProductItem[];
}) {
  const { pushToast } = useToast();
  const queryClient = useQueryClient();

  const [product, setProduct] = React.useState(complaint.product ?? "Unknown");
  const [category, setCategory] = React.useState<string>(complaint.category ?? "");
  const [priority, setPriority] = React.useState<string>(complaint.priority ?? "");
  const [sentiment, setSentiment] = React.useState<string>(complaint.sentiment ?? "");
  const [summary, setSummary] = React.useState(complaint.summary ?? "");
  const [priorityReason, setPriorityReason] = React.useState(complaint.priority_reason ?? "");
  const [needsReview, setNeedsReview] = React.useState(complaint.needs_review);
  const [showOriginal, setShowOriginal] = React.useState(false);

  React.useEffect(() => {
    setProduct(complaint.product ?? "Unknown");
    setCategory(complaint.category ?? "");
    setPriority(complaint.priority ?? "");
    setSentiment(complaint.sentiment ?? "");
    setSummary(complaint.summary ?? "");
    setPriorityReason(complaint.priority_reason ?? "");
    setNeedsReview(complaint.needs_review);
  }, [complaint]);

  const mutation = useMutation({
    mutationFn: (payload: AnalysisCorrectionRequest) =>
      apiClient.updateComplaintAnalysis(complaint.id, payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(["complaints", "detail", complaint.id], updated);
      void queryClient.invalidateQueries({ queryKey: ["complaints", "history", complaint.id] });
      void queryClient.invalidateQueries({ queryKey: ["complaints", "list"] });
      void queryClient.invalidateQueries({ queryKey: ["complaints", "grouped"] });
      pushToast("Complaint details updated.");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to save changes.";
      pushToast(msg, "error");
    },
  });

  const isDirty =
    product !== (complaint.product ?? "Unknown") ||
    category !== (complaint.category ?? "") ||
    priority !== (complaint.priority ?? "") ||
    sentiment !== (complaint.sentiment ?? "") ||
    summary !== (complaint.summary ?? "") ||
    priorityReason !== (complaint.priority_reason ?? "") ||
    needsReview !== complaint.needs_review;

  function handleSave(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const payload: AnalysisCorrectionRequest = {};
    if (product !== (complaint.product ?? "Unknown")) payload.product = product;
    if (category && category !== (complaint.category ?? "")) {
      payload.category = category as ComplaintCategory;
    }
    if (priority && priority !== (complaint.priority ?? "")) {
      payload.priority = priority as ComplaintPriority;
    }
    if (sentiment && sentiment !== (complaint.sentiment ?? "")) {
      payload.sentiment = sentiment as ComplaintSentiment;
    }
    if (summary.trim() !== (complaint.summary ?? "")) {
      payload.summary = summary.trim();
    }
    if (priorityReason.trim() !== (complaint.priority_reason ?? "")) {
      payload.priority_reason = priorityReason.trim();
    }
    if (needsReview !== complaint.needs_review) {
      payload.needs_review = needsReview;
    }
    if (Object.keys(payload).length === 0) return;
    mutation.mutate(payload);
  }

  return (
    <section className="rounded-md border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-950">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
            Triage &amp; Summary
          </h2>
          {complaint.admin_corrected ? (
            <span className="inline-flex items-center gap-1.5 rounded border border-neutral-200 bg-neutral-50 px-2 py-0.5 text-[11px] font-medium text-accent dark:border-neutral-800 dark:bg-neutral-900">
              <span className="h-1.5 w-1.5 rounded-full bg-accent" aria-hidden="true" />
              Corrected by admin
            </span>
          ) : (
            <span className="inline-flex items-center rounded border border-neutral-200 bg-neutral-50 px-2 py-0.5 text-[11px] font-medium text-neutral-600 dark:border-neutral-800 dark:bg-neutral-900 dark:text-neutral-400">
              Suggested
            </span>
          )}
        </div>

        <div className="flex items-center gap-3 text-xs text-neutral-500">
          {typeof complaint.confidence === "number" ? (
            <span>Confidence: {Math.round(complaint.confidence * 100)}%</span>
          ) : null}
          {complaint.admin_corrected && complaint.ai_original ? (
            <button
              type="button"
              onClick={() => setShowOriginal((v) => !v)}
              className="text-neutral-600 underline-offset-4 hover:underline dark:text-neutral-400"
            >
              {showOriginal ? "Hide original" : "View original"}
            </button>
          ) : null}
        </div>
      </div>

      {showOriginal && complaint.ai_original ? (
        <div className="mb-4 rounded border border-neutral-200 bg-neutral-50 p-3 text-xs text-neutral-600 dark:border-neutral-800 dark:bg-neutral-900/50 dark:text-neutral-400">
          <p className="mb-1 font-medium text-neutral-800 dark:text-neutral-200">
            Initial suggested values
          </p>
          <p>
            Product: {String(complaint.ai_original.product ?? "-")} · Category:{" "}
            {String(complaint.ai_original.category ?? "-")} · Priority:{" "}
            {String(complaint.ai_original.priority ?? "-")}
          </p>
          {complaint.ai_original.summary ? (
            <p className="mt-1">{String(complaint.ai_original.summary)}</p>
          ) : null}
        </div>
      ) : null}

      <form onSubmit={handleSave} className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label
              htmlFor="edit-product"
              className="mb-1 block text-xs font-medium text-neutral-600 dark:text-neutral-400"
            >
              Product
            </label>
            <Select
              id="edit-product"
              className="w-full"
              value={product}
              onChange={(e) => setProduct(e.target.value)}
            >
              {products.map((p) => (
                <option key={p.id} value={p.canonical_name}>
                  {p.canonical_name}
                </option>
              ))}
              <option value="Unknown">Unknown</option>
            </Select>
          </div>

          <div>
            <label
              htmlFor="edit-category"
              className="mb-1 block text-xs font-medium text-neutral-600 dark:text-neutral-400"
            >
              Category
            </label>
            <Select
              id="edit-category"
              className="w-full"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              <option value="" disabled>
                Select category
              </option>
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </Select>
          </div>

          <div>
            <label
              htmlFor="edit-priority"
              className="mb-1 block text-xs font-medium text-neutral-600 dark:text-neutral-400"
            >
              Priority
            </label>
            <Select
              id="edit-priority"
              className="w-full"
              value={priority}
              onChange={(e) => setPriority(e.target.value)}
            >
              <option value="" disabled>
                Select priority
              </option>
              {PRIORITIES.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </Select>
          </div>

          <div>
            <label
              htmlFor="edit-sentiment"
              className="mb-1 block text-xs font-medium text-neutral-600 dark:text-neutral-400"
            >
              Sentiment
            </label>
            <Select
              id="edit-sentiment"
              className="w-full"
              value={sentiment}
              onChange={(e) => setSentiment(e.target.value)}
            >
              <option value="" disabled>
                Select sentiment
              </option>
              {SENTIMENTS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </Select>
          </div>
        </div>

        <div>
          <label
            htmlFor="edit-summary"
            className="mb-1 block text-xs font-medium text-neutral-600 dark:text-neutral-400"
          >
            Summary
          </label>
          <textarea
            id="edit-summary"
            rows={2}
            maxLength={600}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            className="w-full rounded-md border border-neutral-200 bg-white px-3 py-2 text-sm text-neutral-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-100"
          />
        </div>

        <div>
          <label
            htmlFor="edit-priority-reason"
            className="mb-1 block text-xs font-medium text-neutral-600 dark:text-neutral-400"
          >
            Priority reason
          </label>
          <textarea
            id="edit-priority-reason"
            rows={2}
            maxLength={400}
            value={priorityReason}
            onChange={(e) => setPriorityReason(e.target.value)}
            className="w-full rounded-md border border-neutral-200 bg-white px-3 py-2 text-sm text-neutral-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-100"
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <label className="inline-flex items-center gap-2 text-xs text-neutral-700 dark:text-neutral-300">
            <input
              type="checkbox"
              checked={needsReview}
              onChange={(e) => setNeedsReview(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-neutral-300 text-accent focus:ring-accent"
            />
            Needs review
          </label>

          <Button type="submit" size="sm" disabled={!isDirty || mutation.isPending}>
            {mutation.isPending ? "Saving..." : "Save changes"}
          </Button>
        </div>
      </form>

      {complaint.key_issues && complaint.key_issues.length > 0 ? (
        <div className="mt-4 border-t border-neutral-100 pt-3 dark:border-neutral-900">
          <h3 className="mb-1.5 text-xs font-medium text-neutral-600 dark:text-neutral-400">
            Key issues
          </h3>
          <ul className="list-disc space-y-1 pl-4 text-xs text-neutral-800 dark:text-neutral-200">
            {complaint.key_issues.map((issue, idx) => (
              <li key={idx}>{issue}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
