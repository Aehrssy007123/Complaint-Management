"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { FolderTree, List, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { apiClient, type ComplaintFilterQuery, type ComplaintSortField } from "@/lib/api-client";
import { ComplaintFilters } from "./complaint-filters";
import { ComplaintsGroupedView } from "./complaints-grouped";
import { ComplaintsTable } from "./complaints-table";

type ViewMode = "table" | "grouped";

export function ComplaintsWorkspace() {
  const [viewMode, setViewMode] = React.useState<ViewMode>("table");
  const [filters, setFilters] = React.useState<ComplaintFilterQuery>({
    sort: "created_at_desc",
    page: 1,
    page_size: 20,
  });

  const productsQuery = useQuery({
    queryKey: ["products"],
    queryFn: () => apiClient.listProducts(),
  });

  const listQuery = useQuery({
    queryKey: ["complaints", "list", filters],
    queryFn: () => apiClient.listComplaints(filters),
    enabled: viewMode === "table",
  });

  const groupedQuery = useQuery({
    queryKey: [
      "complaints",
      "grouped",
      filters.priority,
      filters.category,
      filters.product,
      filters.status,
      filters.date_from,
      filters.date_to,
      filters.q,
    ],
    queryFn: () =>
      apiClient.listGroupedComplaints({
        priority: filters.priority,
        category: filters.category,
        product: filters.product,
        status: filters.status,
        date_from: filters.date_from,
        date_to: filters.date_to,
        q: filters.q,
      }),
    enabled: viewMode === "grouped",
  });

  const activeQuery = viewMode === "table" ? listQuery : groupedQuery;

  function handleResetFilters() {
    setFilters({
      sort: "created_at_desc",
      page: 1,
      page_size: 20,
    });
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-neutral-900 dark:text-neutral-100">
            Complaints
          </h1>
          <p className="text-xs text-neutral-500">
            Customer and dealer voice complaints triaged by product, category, and priority.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div
            role="group"
            aria-label="Complaint view mode"
            className="inline-flex rounded-md border border-neutral-200 bg-white p-0.5 dark:border-neutral-800 dark:bg-neutral-950"
          >
            <button
              type="button"
              onClick={() => setViewMode("table")}
              className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                viewMode === "table"
                  ? "bg-neutral-100 text-neutral-900 dark:bg-neutral-900 dark:text-neutral-100"
                  : "text-neutral-600 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-neutral-100"
              }`}
            >
              <List className="h-3.5 w-3.5" />
              Table
            </button>
            <button
              type="button"
              onClick={() => setViewMode("grouped")}
              className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                viewMode === "grouped"
                  ? "bg-neutral-100 text-neutral-900 dark:bg-neutral-900 dark:text-neutral-100"
                  : "text-neutral-600 hover:text-neutral-900 dark:text-neutral-400 dark:hover:text-neutral-100"
              }`}
            >
              <FolderTree className="h-3.5 w-3.5" />
              Grouped
            </button>
          </div>
        </div>
      </div>

      <ComplaintFilters
        filters={filters}
        products={productsQuery.data?.products ?? []}
        onChange={setFilters}
        onReset={handleResetFilters}
      />

      {activeQuery.isError ? (
        <div
          role="alert"
          className="flex items-center justify-between rounded-md border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700 dark:border-red-900/60 dark:bg-red-950/30 dark:text-red-400"
        >
          <span>Failed to load complaints. Check your session or API connection.</span>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => activeQuery.refetch()}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Retry
          </Button>
        </div>
      ) : null}

      {viewMode === "table" ? (
        <ComplaintsTable
          data={listQuery.data}
          isLoading={listQuery.isLoading}
          sort={(filters.sort ?? "created_at_desc") as ComplaintSortField}
          onSortChange={(nextSort) =>
            setFilters((prev) => ({ ...prev, sort: nextSort, page: 1 }))
          }
          onPageChange={(nextPage) =>
            setFilters((prev) => ({ ...prev, page: nextPage }))
          }
        />
      ) : (
        <ComplaintsGroupedView
          data={groupedQuery.data}
          isLoading={groupedQuery.isLoading}
        />
      )}
    </div>
  );
}
