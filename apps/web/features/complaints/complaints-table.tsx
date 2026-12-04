"use client";

import * as React from "react";
import Link from "next/link";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  useReactTable,
} from "@tanstack/react-table";
import { ArrowUpDown, ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type {
  ComplaintListItem,
  ComplaintListResponse,
  ComplaintSortField,
} from "@/lib/api-client";
import { SlaBadge } from "./sla-badge";
import { PriorityBadge, ProcessingBadge, StatusBadge } from "./status-badges";

const columnHelper = createColumnHelper<ComplaintListItem>();

function formatShortDate(iso: string | null | undefined): string {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "-";
  return d.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

interface ComplaintsTableProps {
  data?: ComplaintListResponse;
  isLoading: boolean;
  sort: ComplaintSortField;
  onSortChange: (nextSort: ComplaintSortField) => void;
  onPageChange: (nextPage: number) => void;
}

export function ComplaintsTable({
  data,
  isLoading,
  sort,
  onSortChange,
  onPageChange,
}: ComplaintsTableProps) {
  const columns = React.useMemo(
    () => [
      columnHelper.accessor("created_at", {
        header: () => (
          <button
            type="button"
            className="inline-flex items-center gap-1 font-medium hover:text-neutral-900 dark:hover:text-neutral-100"
            onClick={() =>
              onSortChange(
                sort === "created_at_desc" ? "created_at_asc" : "created_at_desc",
              )
            }
          >
            Created
            <ArrowUpDown className="h-3 w-3" />
          </button>
        ),
        cell: (info) => {
          const row = info.row.original;
          return (
            <SlaBadge
              slaDueAt={info.getValue()}
              status={row.status}
              resolvedAt={row.resolved_at}
            />
          );
        },
      }),
      columnHelper.accessor("product", {
        header: "Product",
        cell: (info) => (
          <span className="font-medium text-neutral-900 dark:text-neutral-100">
            {info.getValue() ?? "-"}
          </span>
        ),
      }),
      columnHelper.accessor("category", {
        header: "Category",
        cell: (info) => (
          <span className="text-xs text-neutral-700 dark:text-neutral-300">
            {info.getValue() ?? "-"}
          </span>
        ),
      }),
      columnHelper.accessor("summary", {
        header: "Summary",
        cell: (info) => {
          const row = info.row.original;
          return (
            <div className="max-w-md space-y-1">
              <Link
                href={`/complaints/${row.id}`}
                className="line-clamp-2 text-xs text-neutral-800 hover:text-accent hover:underline dark:text-neutral-200"
              >
                {info.getValue() || row.original_filename}
              </Link>
              {row.needs_review ? (
                <span className="inline-block rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-800 dark:border-amber-900/60 dark:bg-amber-950/30 dark:text-amber-300">
                  Needs review
                </span>
              ) : null}
            </div>
          );
        },
      }),
      columnHelper.accessor("priority", {
        header: () => (
          <button
            type="button"
            className="inline-flex items-center gap-1 font-medium hover:text-neutral-900 dark:hover:text-neutral-100"
            onClick={() =>
              onSortChange(sort === "priority_desc" ? "priority_asc" : "priority_desc")
            }
          >
            Priority
            <ArrowUpDown className="h-3 w-3" />
          </button>
        ),
        cell: (info) => <PriorityBadge priority={info.getValue()} />,
      }),
      columnHelper.accessor("status", {
        header: "Status",
        cell: (info) => <StatusBadge status={info.getValue()} />,
      }),
      columnHelper.accessor("processing_state", {
        header: "Pipeline",
        cell: (info) => <ProcessingBadge state={info.getValue()} />,
      }),
      columnHelper.accessor("sla_due_at", {
        header: () => (
          <button
            type="button"
            className="inline-flex items-center gap-1 font-medium hover:text-neutral-900 dark:hover:text-neutral-100"
            onClick={() => onSortChange("sla_due_at_asc")}
          >
            SLA due
            <ArrowUpDown className="h-3 w-3" />
          </button>
        ),
        cell: (info) => {
          const row = info.row.original;
          return (
            <SlaBadge
              slaDueAt={info.getValue()}
              status={row.status}
              resolvedAt={row.resolved_at}
            />
          );
        },
      }),
    ],
    [onSortChange, sort],
  );

  const table = useReactTable({
    data: data?.items ?? [],
    columns,
    getCoreRowModel: getCoreRowModel(),
  });

  if (isLoading) {
    return (
      <div className="rounded-md border border-neutral-200 bg-white p-4 dark:border-neutral-800 dark:bg-neutral-950">
        <div className="space-y-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <Skeleton key={idx} className="h-10 w-full" />
          ))}
        </div>
      </div>
    );
  }

  const items = data?.items ?? [];
  const meta = data?.meta;

  if (items.length === 0) {
    return (
      <div className="rounded-md border border-neutral-200 bg-white px-6 py-12 text-center dark:border-neutral-800 dark:bg-neutral-950">
        <p className="text-sm font-medium text-neutral-900 dark:text-neutral-100">
          No complaints found
        </p>
        <p className="mt-1 text-xs text-neutral-500">
          Try clearing filters or upload a new voice recording.
        </p>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-md border border-neutral-200 bg-white dark:border-neutral-800 dark:bg-neutral-950">
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left text-sm">
          <thead>
            {table.getHeaderGroups().map((headerGroup) => (
              <tr
                key={headerGroup.id}
                className="border-b border-neutral-200 bg-neutral-50 text-xs font-medium text-neutral-600 dark:border-neutral-800 dark:bg-neutral-900/60 dark:text-neutral-400"
              >
                {headerGroup.headers.map((header) => (
                  <th key={header.id} className="px-3 py-2.5">
                    {header.isPlaceholder
                      ? null
                      : flexRender(header.column.columnDef.header, header.getContext())}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-neutral-200 dark:divide-neutral-800">
            {table.getRowModel().rows.map((row) => (
              <tr
                key={row.id}
                className="transition-colors hover:bg-neutral-50 dark:hover:bg-neutral-900/40"
              >
                {row.getVisibleCells().map((cell) => (
                  <td key={cell.id} className="px-3 py-2.5 align-top">
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {meta ? (
        <div className="flex items-center justify-between border-t border-neutral-200 px-3 py-2.5 text-xs text-neutral-600 dark:border-neutral-800 dark:text-neutral-400">
          <span>
            Showing page {meta.page} of {Math.max(meta.total_pages, 1)} ({meta.total} total)
          </span>
          <div className="flex items-center gap-1.5">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={meta.page <= 1}
              onClick={() => onPageChange(meta.page - 1)}
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Previous
            </Button>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={meta.page >= meta.total_pages}
              onClick={() => onPageChange(meta.page + 1)}
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
