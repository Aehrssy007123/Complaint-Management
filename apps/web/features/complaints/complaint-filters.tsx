"use client";

import * as React from "react";
import { Download, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import {
  apiClient,
  type ComplaintCategory,
  type ComplaintFilterQuery,
  type ComplaintPriority,
  type ComplaintStatus,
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
const STATUSES: { value: ComplaintStatus; label: string }[] = [
  { value: "pending", label: "Pending" },
  { value: "in_progress", label: "In progress" },
  { value: "resolved", label: "Resolved" },
];

interface ComplaintFiltersProps {
  filters: ComplaintFilterQuery;
  products: ProductItem[];
  onChange: (next: ComplaintFilterQuery) => void;
  onReset: () => void;
}

export function ComplaintFilters({
  filters,
  products,
  onChange,
  onReset,
}: ComplaintFiltersProps) {
  function updateField<K extends keyof ComplaintFilterQuery>(
    key: K,
    value: ComplaintFilterQuery[K],
  ) {
    onChange({
      ...filters,
      [key]: value || undefined,
      page: 1,
    });
  }

  const hasActiveFilters = Boolean(
    filters.q ||
      filters.priority ||
      filters.category ||
      filters.product ||
      filters.status ||
      filters.date_from ||
      filters.date_to,
  );

  const exportUrl = apiClient.getExportCsvUrl({
    priority: filters.priority,
    category: filters.category,
    product: filters.product,
    status: filters.status,
    date_from: filters.date_from,
    date_to: filters.date_to,
    q: filters.q,
  });

  return (
    <div className="rounded-md border border-neutral-200 bg-white p-3 dark:border-neutral-800 dark:bg-neutral-950">
      <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-6">
        <Input
          type="search"
          aria-label="Search complaints"
          placeholder="Search summary or product..."
          value={filters.q ?? ""}
          onChange={(e) => updateField("q", e.target.value)}
          className="lg:col-span-2"
        />

        <Select
          aria-label="Filter by product"
          value={filters.product ?? ""}
          onChange={(e) => updateField("product", e.target.value)}
        >
          <option value="">All products</option>
          {products.map((p) => (
            <option key={p.id} value={p.canonical_name}>
              {p.canonical_name}
            </option>
          ))}
          <option value="Unknown">Unknown</option>
        </Select>

        <Select
          aria-label="Filter by category"
          value={filters.category ?? ""}
          onChange={(e) =>
            updateField("category", (e.target.value || undefined) as ComplaintCategory | undefined)
          }
        >
          <option value="">All categories</option>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </Select>

        <Select
          aria-label="Filter by priority"
          value={filters.priority ?? ""}
          onChange={(e) =>
            updateField("priority", (e.target.value || undefined) as ComplaintPriority | undefined)
          }
        >
          <option value="">All priorities</option>
          {PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </Select>

        <Select
          aria-label="Filter by status"
          value={filters.status ?? ""}
          onChange={(e) =>
            updateField("status", (e.target.value || undefined) as ComplaintStatus | undefined)
          }
        >
          <option value="">All statuses</option>
          {STATUSES.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </Select>
      </div>

      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-neutral-100 pt-2.5 dark:border-neutral-900">
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-1.5 text-xs text-neutral-500">
            <span>From</span>
            <Input
              type="date"
              aria-label="Date from"
              className="h-8 w-auto text-xs"
              value={filters.date_from ? filters.date_from.slice(0, 10) : ""}
              onChange={(e) =>
                updateField(
                  "date_from",
                  e.target.value ? `${e.target.value}T00:00:00Z` : undefined,
                )
              }
            />
          </label>
          <label className="flex items-center gap-1.5 text-xs text-neutral-500">
            <span>To</span>
            <Input
              type="date"
              aria-label="Date to"
              className="h-8 w-auto text-xs"
              value={filters.date_to ? filters.date_to.slice(0, 10) : ""}
              onChange={(e) =>
                updateField(
                  "date_to",
                  e.target.value ? `${e.target.value}T23:59:59Z` : undefined,
                )
              }
            />
          </label>

          {hasActiveFilters ? (
            <Button type="button" variant="ghost" size="sm" onClick={onReset}>
              <RotateCcw className="h-3.5 w-3.5" />
              Clear
            </Button>
          ) : null}
        </div>

        <a
          href={exportUrl}
          className="inline-flex h-8 items-center gap-1.5 rounded-md border border-neutral-200 bg-white px-2.5 text-xs font-medium text-neutral-700 hover:bg-neutral-50 dark:border-neutral-800 dark:bg-neutral-950 dark:text-neutral-300 dark:hover:bg-neutral-900"
        >
          <Download className="h-3.5 w-3.5" />
          Export CSV
        </a>
      </div>
    </div>
  );
}
