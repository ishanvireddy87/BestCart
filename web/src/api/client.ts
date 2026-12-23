import type {
  AddItemRequest,
  AnswerRequest,
  CatalogOut,
  ChangeItemRequest,
  CheckoutOut,
  CompareRequest,
  CompareResponse,
  ComparisonRecord,
  DeleteAccountRequest,
  ListItemOut,
  ListOut,
  LoginRequest,
  MeOut,
  PlatformInfo,
  ProductCompareOut,
  SettingsRequest,
  SignupRequest,
  UserOut,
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

interface StatusOut {
  status: string;
}

export function createClient(fetchFn: Fetch = (input, init) => fetch(input, init)) {
  async function request<T>(path: string, init?: RequestInit): Promise<T> {
    const response = await fetchFn(path, init);
    const body: unknown = await response.json().catch(() => null);
    if (!response.ok) throw new ApiError(response.status, describeFailure(response.status, body));
    return body as T;
  }

  const send = (method: string, payload?: unknown): RequestInit => ({
    method,
    headers: { "Content-Type": "application/json" },
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
  const post = (payload: unknown): RequestInit => send("POST", payload);

  return {
    platforms: () => request<PlatformInfo[]>("/platforms"),
    compare: (body: CompareRequest) => request<CompareResponse>("/compare", post(body)),
    answer: (threadId: string, body: AnswerRequest) =>
      request<CompareResponse>(`/compare/${encodeURIComponent(threadId)}/answer`, post(body)),
    history: (limit = 20) => request<ComparisonRecord[]>(`/history?limit=${limit}`),
    historyItem: (id: number) => request<ComparisonRecord>(`/history/${id}`),
    me: () => request<MeOut>("/auth/me"),
    signup: (body: SignupRequest) => request<UserOut>("/auth/signup", post(body)),
    login: (body: LoginRequest) => request<UserOut>("/auth/login", post(body)),
    logout: () => request<StatusOut>("/auth/logout", send("POST")),
    saveSettings: (body: SettingsRequest) => request<UserOut>("/auth/settings", send("PUT", body)),
    deleteAccount: (body: DeleteAccountRequest) =>
      request<StatusOut>("/auth/delete-account", post(body)),
    catalog: () => request<CatalogOut>("/catalog"),
    productCompare: (productId: string) =>
      request<ProductCompareOut>(`/catalog/products/${encodeURIComponent(productId)}/compare`),
    list: () => request<ListOut>("/list"),
    addItem: (body: AddItemRequest) => request<ListItemOut>("/list/items", post(body)),
    changeItem: (id: number, body: ChangeItemRequest) =>
      request<ListItemOut>(`/list/items/${id}`, send("PATCH", body)),
    removeItem: (id: number) => request<StatusOut>(`/list/items/${id}`, send("DELETE")),
    checkout: () => request<CheckoutOut>("/list/checkout"),
  };
}

export type Client = ReturnType<typeof createClient>;
