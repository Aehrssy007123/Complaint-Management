import type { components, paths } from "@/lib/types/api.generated";

export type HealthResponse = components["schemas"]["HealthResponse"];
export type LoginRequest = components["schemas"]["LoginRequest"];
export type UserPublic = components["schemas"]["UserPublic"];
export type AuthMessageResponse = components["schemas"]["AuthMessageResponse"];
export type ProductListResponse = components["schemas"]["ProductListResponse"];
export type ProductItem = components["schemas"]["ProductItem"];
export type ComplaintUploadResponse = components["schemas"]["ComplaintUploadResponse"];
export type ComplaintListItem = components["schemas"]["ComplaintListItem"];
export type ComplaintListResponse = components["schemas"]["ComplaintListResponse"];
export type ComplaintGroupedResponse = components["schemas"]["ComplaintGroupedResponse"];
export type ComplaintDetailResponse = components["schemas"]["ComplaintDetailResponse"];
export type ComplaintHistoryResponse = components["schemas"]["ComplaintHistoryResponse"];
export type SimilarComplaintsResponse = components["schemas"]["SimilarComplaintsResponse"];
export type AnalyticsSummaryResponse = components["schemas"]["AnalyticsSummaryResponse"];
export type AnalysisCorrectionRequest = components["schemas"]["AnalysisCorrectionRequest"];
export type ComplaintCategory = components["schemas"]["ComplaintCategory"];
export type ComplaintPriority = components["schemas"]["ComplaintPriority"];
export type ComplaintSentiment = components["schemas"]["ComplaintSentiment"];
export type ComplaintStatus = components["schemas"]["ComplaintStatus"];
export type ProcessingState = components["schemas"]["ProcessingState"];
export type ComplaintSortField = components["schemas"]["ComplaintSortField"];

export type ComplaintFilterQuery = NonNullable<
  paths["/api/v1/complaints"]["get"]["parameters"]["query"]
>;

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function getApiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";
}

function buildQueryString(params: Record<string, string | number | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && String(value).trim() !== "") {
      sp.set(key, String(value));
    }
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const url = `${getApiBaseUrl()}${path}`;
  const response = await fetch(url, {
    ...init,
    credentials: "include",
    headers: {
      Accept: "application/json",
      ...(init.body && !(init.body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : {}),
      ...init.headers,
    },
  });

  if (!response.ok) {
    let code = `http_${response.status}`;
    let message = response.statusText || "Request failed";
    try {
      const payload = (await response.json()) as {
        error?: { code?: string; message?: string };
      };
      if (payload.error?.code) code = payload.error.code;
      if (payload.error?.message) message = payload.error.message;
    } catch {
      // Ignore non-JSON error body
    }
    throw new ApiError(response.status, code, message);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getHealth(): Promise<HealthResponse> {
    return request<HealthResponse>("/health", { method: "GET", cache: "no-store" });
  },

  login(body: LoginRequest): Promise<AuthMessageResponse> {
    return request<AuthMessageResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  logout(): Promise<AuthMessageResponse> {
    return request<AuthMessageResponse>("/auth/logout", {
      method: "POST",
    });
  },

  getMe(): Promise<UserPublic> {
    return request<UserPublic>("/auth/me", { method: "GET", cache: "no-store" });
  },

  listProducts(): Promise<ProductListResponse> {
    return request<ProductListResponse>("/products", { method: "GET" });
  },

  uploadComplaint(formData: FormData): Promise<ComplaintUploadResponse> {
    return request<ComplaintUploadResponse>("/complaints", {
      method: "POST",
      body: formData,
    });
  },

  listComplaints(query: ComplaintFilterQuery = {}): Promise<ComplaintListResponse> {
    const qs = buildQueryString(query as Record<string, string | number | undefined>);
    return request<ComplaintListResponse>(`/complaints${qs}`, {
      method: "GET",
      cache: "no-store",
    });
  },

  listGroupedComplaints(
    query: Omit<ComplaintFilterQuery, "sort" | "page" | "page_size"> = {},
  ): Promise<ComplaintGroupedResponse> {
    const qs = buildQueryString(query as Record<string, string | number | undefined>);
    return request<ComplaintGroupedResponse>(`/complaints/grouped${qs}`, {
      method: "GET",
      cache: "no-store",
    });
  },

  getComplaintDetail(id: string): Promise<ComplaintDetailResponse> {
    return request<ComplaintDetailResponse>(`/complaints/${id}`, {
      method: "GET",
      cache: "no-store",
    });
  },

  getComplaintAudioUrl(id: string): string {
    return `${getApiBaseUrl()}/complaints/${id}/audio`;
  },

  getComplaintHistory(id: string): Promise<ComplaintHistoryResponse> {
    return request<ComplaintHistoryResponse>(`/complaints/${id}/history`, {
      method: "GET",
      cache: "no-store",
    });
  },

  getSimilarComplaints(id: string): Promise<SimilarComplaintsResponse> {
    return request<SimilarComplaintsResponse>(`/complaints/${id}/similar`, {
      method: "GET",
      cache: "no-store",
    });
  },

  getComplaintStreamUrl(): string {
    return `${getApiBaseUrl()}/complaints/stream`;
  },

  getAnalyticsSummary(trendDays = 30): Promise<AnalyticsSummaryResponse> {
    return request<AnalyticsSummaryResponse>(`/analytics/summary?trend_days=${trendDays}`, {
      method: "GET",
      cache: "no-store",
    });
  },

  updateComplaintStatus(id: string, status: ComplaintStatus): Promise<ComplaintDetailResponse> {
    return request<ComplaintDetailResponse>(`/complaints/${id}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
  },

  updateComplaintAnalysis(
    id: string,
    payload: AnalysisCorrectionRequest,
  ): Promise<ComplaintDetailResponse> {
    return request<ComplaintDetailResponse>(`/complaints/${id}/analysis`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  retryComplaint(id: string): Promise<ComplaintUploadResponse> {
    return request<ComplaintUploadResponse>(`/complaints/${id}/retry`, {
      method: "POST",
    });
  },

  getExportCsvUrl(
    query: Omit<ComplaintFilterQuery, "sort" | "page" | "page_size"> = {},
  ): string {
    const qs = buildQueryString(query as Record<string, string | number | undefined>);
    return `${getApiBaseUrl()}/complaints/export.csv${qs}`;
  },
};
