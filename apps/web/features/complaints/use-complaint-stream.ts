"use client";

import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import { apiClient, type ProcessingState } from "@/lib/api-client";

interface ComplaintStateEvent {
  complaint_id: string;
  processing_state: ProcessingState;
  error_message?: string | null;
  timestamp?: string;
}

export function useComplaintStream(enabled = true) {
  const queryClient = useQueryClient();

  React.useEffect(() => {
    if (!enabled || typeof window === "undefined" || typeof EventSource === "undefined") {
      return;
    }

    const source = new EventSource(apiClient.getComplaintStreamUrl(), {
      withCredentials: true,
    });

    const onStateEvent = (event: MessageEvent<string>) => {
      try {
        const parsed = JSON.parse(event.data) as ComplaintStateEvent;
        if (parsed.complaint_id) {
          void queryClient.invalidateQueries({
            queryKey: ["complaints", "detail", parsed.complaint_id],
          });
          void queryClient.invalidateQueries({
            queryKey: ["complaints", "similar", parsed.complaint_id],
          });
        }
      } catch {
        // Ignore malformed event payloads
      }
      void queryClient.invalidateQueries({ queryKey: ["complaints", "list"] });
      void queryClient.invalidateQueries({ queryKey: ["complaints", "grouped"] });
      void queryClient.invalidateQueries({ queryKey: ["analytics", "summary"] });
    };

    source.addEventListener("complaint_state", onStateEvent as EventListener);

    return () => {
      source.removeEventListener("complaint_state", onStateEvent as EventListener);
      source.close();
    };
  }, [enabled, queryClient]);
}
