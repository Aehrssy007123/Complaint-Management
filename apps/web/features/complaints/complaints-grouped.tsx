"use client";

import * as React from "react";
import Link from "next/link";
import { ChevronDown, ChevronRight } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import type { ComplaintGroupedResponse } from "@/lib/api-client";
import { PriorityBadge, ProcessingBadge, StatusBadge } from "./status-badges";

interface ComplaintsGroupedProps {
  data?: ComplaintGroupedResponse;
  isLoading: boolean;
}

export function ComplaintsGroupedView({ data, isLoading }: ComplaintsGroupedProps) {
  const [collapsedProducts, setCollapsedProducts] = React.useState<Record<string, boolean>>({});
  const [collapsedCategories, setCollapsedCategories] = React.useState<Record<string, boolean>>({});

  function toggleProduct(product: string) {
    setCollapsedProducts((prev) => ({ ...prev, [product]: !prev[product] }));
  }

  function toggleCategory(key: string) {
    setCollapsedCategories((prev) => ({ ...prev, [key]: !prev[key] }));
  }

  if (isLoading) {
    return (
      <div className="space-y-3">
        {Array.from({ length: 3 }).map((_, idx) => (
          <Skeleton key={idx} className="h-24 w-full" />
        ))}
      </div>
    );
  }

  const groups = data?.groups ?? [];
  if (groups.length === 0) {
    return (
      <div className="rounded-md border border-neutral-200 bg-white px-6 py-12 text-center dark:border-neutral-800 dark:bg-neutral-950">
        <p className="text-sm font-medium text-neutral-900 dark:text-neutral-100">
          No grouped complaints found
        </p>
        <p className="mt-1 text-xs text-neutral-500">
          Adjust active filters to inspect Product and Category breakdowns.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {groups.map((productGroup) => {
        const isProductCollapsed = Boolean(collapsedProducts[productGroup.product]);
        return (
          <section
            key={productGroup.product}
            className="overflow-hidden rounded-md border border-neutral-200 bg-white dark:border-neutral-800 dark:bg-neutral-950"
          >
            <button
              type="button"
              onClick={() => toggleProduct(productGroup.product)}
              className="flex w-full items-center justify-between bg-neutral-50 px-4 py-2.5 text-left hover:bg-neutral-100 dark:bg-neutral-900/60 dark:hover:bg-neutral-900"
              aria-expanded={!isProductCollapsed}
            >
              <div className="flex items-center gap-2">
                {isProductCollapsed ? (
                  <ChevronRight className="h-4 w-4 text-neutral-500" />
                ) : (
                  <ChevronDown className="h-4 w-4 text-neutral-500" />
                )}
                <span className="text-sm font-semibold text-neutral-900 dark:text-neutral-100">
                  {productGroup.product}
                </span>
              </div>
              <Badge>{productGroup.total_count}</Badge>
            </button>

            {!isProductCollapsed ? (
              <div className="divide-y divide-neutral-200 dark:divide-neutral-800">
                {productGroup.categories.map((catBucket) => {
                  const catKey = `${productGroup.product}::${catBucket.category}`;
                  const isCatCollapsed = Boolean(collapsedCategories[catKey]);
                  return (
                    <div key={catKey}>
                      <button
                        type="button"
                        onClick={() => toggleCategory(catKey)}
                        className="flex w-full items-center justify-between px-6 py-2 text-left hover:bg-neutral-50 dark:hover:bg-neutral-900/40"
                        aria-expanded={!isCatCollapsed}
                      >
                        <div className="flex items-center gap-2">
                          {isCatCollapsed ? (
                            <ChevronRight className="h-3.5 w-3.5 text-neutral-400" />
                          ) : (
                            <ChevronDown className="h-3.5 w-3.5 text-neutral-400" />
                          )}
                          <span className="text-xs font-medium text-neutral-800 dark:text-neutral-200">
                            {catBucket.category}
                          </span>
                        </div>
                        <span className="text-xs text-neutral-500">{catBucket.count}</span>
                      </button>

                      {!isCatCollapsed ? (
                        <ul className="divide-y divide-neutral-100 border-t border-neutral-100 dark:divide-neutral-900 dark:border-neutral-900">
                          {catBucket.items.map((item) => (
                            <li
                              key={item.id}
                              className="flex flex-wrap items-center justify-between gap-3 px-8 py-2.5 text-xs hover:bg-neutral-50 dark:hover:bg-neutral-900/30"
                            >
                              <div className="min-w-0 flex-1">
                                <Link
                                  href={`/complaints/${item.id}`}
                                  className="line-clamp-1 font-medium text-neutral-800 hover:text-accent hover:underline dark:text-neutral-200"
                                >
                                  {item.summary || item.original_filename}
                                </Link>
                              </div>
                              <div className="flex items-center gap-3">
                                <PriorityBadge priority={item.priority} />
                                <StatusBadge status={item.status} />
                                <ProcessingBadge state={item.processing_state} />
                              </div>
                            </li>
                          ))}
                        </ul>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            ) : null}
          </section>
        );
      })}
    </div>
  );
}
