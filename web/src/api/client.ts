import type {
  AnswerRequest,
  CompareRequest,
  CompareResponse,
  ComparisonRecord,
  PlatformInfo,
} from "./types";

export type Fetch = (input: string, init?: RequestInit) => Promise<Response>;

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function describeFailure(status: number, body: unknown): string {
  if (typeof body === "object" && body !== null && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
  }
  return `request failed (${status})`;
}

export function createClient(fetchFn: Fetch = (input, init) => fetch(input, init)) {
  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const response = await fetchFn(path, init);
    const body: unknown = await response.json().catch(() => null);
    if (!response.ok) throw new ApiError(response.status, describeFailure(response.status, body));
    return body as T;
  }

  const post = (payload: unknown): RequestInit => ({
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  return {
    platforms: () => request<PlatformInfo[]>("/platforms"),
    compare: (body: CompareRequest) => request<CompareResponse>("/compare", post(body)),
    answer: (threadId: string, body: AnswerRequest) =>
      request<CompareResponse>(`/compare/${encodeURIComponent(threadId)}/answer`, post(body)),
    history: (limit = 20) => request<ComparisonRecord[]>(`/history?limit=${limit}`),
    historyItem: (id: number) => request<ComparisonRecord>(`/history/${id}`),
  };
}

export type Client = ReturnType<typeof createClient>;
