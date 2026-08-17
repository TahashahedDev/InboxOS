import type {
  AIDraftReplyResponse,
  AIImproveResponse,
  AINLSearchResponse,
  AISuggestLabelsResponse,
  AISummarizeResponse,
  AIStatusResponse,
  AuthURLResponse,
  EmailBodyResponse,
  EmailListResponse,
  EmailStats,
  GmailProfile,
  Label,
  LabelCreateRequest,
  LabelUpdateRequest,
  MeResponse,
  Rule,
  RuleCreate,
  RuleRunResponse,
  RuleSimulateRequest,
  RuleSimulateResponse,
  RuleUpdate,
  SendEmailRequest,
  SendEmailResponse,
  StartSyncResponse,
  SyncStatusResponse,
  ThreadResponse,
} from "@/types";

const API_BASE = "/api/v1";

export class APIError extends Error {
  constructor(
    public readonly code: string,
    message: string,
    public readonly status: number,
  ) {
    super(message);
    this.name = "APIError";
  }
}

// Single in-flight refresh promise to avoid concurrent refresh races.
let _refreshing: Promise<boolean> | null = null;

async function tryRefresh(): Promise<boolean> {
  if (_refreshing) return _refreshing;
  _refreshing = fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": "application/json" },
  })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => { _refreshing = null; });
  return _refreshing;
}

const RETRYABLE_STATUS = new Set([502, 503, 504]);
const RETRY_DELAYS = [500, 1500, 3000]; // ms — exponential-ish backoff

async function sleep(ms: number) {
  return new Promise<void>((r) => setTimeout(r, ms));
}

async function request<T>(
  path: string,
  init?: RequestInit,
  _retry = true,
  _attempt = 0,
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      credentials: "include",
      headers: { "Content-Type": "application/json", ...init?.headers },
      ...init,
    });
  } catch {
    // Network-level failure — retry read-only requests up to 3 times
    if (_attempt < RETRY_DELAYS.length && (!init?.method || init.method === "GET")) {
      await sleep(RETRY_DELAYS[_attempt]);
      return request<T>(path, init, _retry, _attempt + 1);
    }
    throw new APIError("NETWORK_ERROR", "Network request failed", 0);
  }

  // On 401, attempt a silent token refresh then retry once.
  // Skip refresh for the refresh endpoint itself to avoid infinite loops.
  if (res.status === 401 && _retry && path !== "/auth/refresh") {
    const refreshed = await tryRefresh();
    if (refreshed) {
      return request<T>(path, init, false, 0);
    }
  }

  // Retry 5xx gateway errors for idempotent requests
  if (
    RETRYABLE_STATUS.has(res.status) &&
    _attempt < RETRY_DELAYS.length &&
    (!init?.method || init.method === "GET")
  ) {
    await sleep(RETRY_DELAYS[_attempt]);
    return request<T>(path, init, _retry, _attempt + 1);
  }

  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new APIError(
      body?.error?.code ?? "UNKNOWN",
      body?.error?.message ?? res.statusText,
      res.status,
    );
  }

  if (res.status === 204) return undefined as unknown as T;
  return res.json() as Promise<T>;
}

export const health = {
  // Health routes are NOT under /api/v1 — they live at /health and /ready directly.
  check: () => fetch("/health", { credentials: "include" }).then((r) => r.json() as Promise<{ status: string }>),
  ready: () => fetch("/ready", { credentials: "include" }).then((r) => r.json() as Promise<{ status: string; checks: Record<string, string> }>),
};

export const auth = {
  getAuthUrl: () => request<AuthURLResponse>("/auth/google"),
  getOutlookAuthUrl: () => request<AuthURLResponse>("/auth/outlook"),
  me: () => request<MeResponse>("/auth/me"),
  refresh: () => request<{ status: string }>("/auth/refresh", { method: "POST" }),
  logout: () => request<{ status: string }>("/auth/logout", { method: "POST" }),
  disconnectGmail: () => request<{ status: string }>("/auth/gmail/disconnect", { method: "DELETE" }),
  disconnectOutlook: () => request<{ status: string }>("/auth/outlook/disconnect", { method: "DELETE" }),
};

export const gmail = {
  profile: () => request<GmailProfile>("/gmail/profile"),
  labels: () => request<Label[]>("/gmail/labels"),
  createLabel: (body: LabelCreateRequest) =>
    request<Label>("/gmail/labels", { method: "POST", body: JSON.stringify(body) }),
  updateLabel: (id: string, body: LabelUpdateRequest) =>
    request<Label>(`/gmail/labels/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteLabel: (id: string) =>
    request<void>(`/gmail/labels/${id}`, { method: "DELETE" }),
};

export const emails = {
  list: (params?: {
    page?: number;
    per_page?: number;
    search?: string;
    unread?: boolean;
    starred?: boolean;
    inbox?: boolean;
    important?: boolean;
    label_id?: string;
    category?: "jobs" | "finance" | "travel" | "newsletters";
    sort?: "newest" | "oldest";
    account_id?: string;
  }) => {
    const q = new URLSearchParams();
    if (params?.page) q.set("page", String(params.page));
    if (params?.per_page) q.set("per_page", String(params.per_page));
    if (params?.search) q.set("search", params.search);
    if (params?.unread) q.set("unread", "true");
    if (params?.starred) q.set("starred", "true");
    if (params?.inbox) q.set("inbox", "true");
    if (params?.important) q.set("important", "true");
    if (params?.label_id) q.set("label_id", params.label_id);
    if (params?.category) q.set("category", params.category);
    if (params?.sort && params.sort !== "newest") q.set("sort", params.sort);
    if (params?.account_id) q.set("account_id", params.account_id);
    const qs = q.toString();
    return request<EmailListResponse>(`/emails${qs ? `?${qs}` : ""}`);
  },
  get: (id: string, account_id?: string) => {
    const qs = account_id ? `?account_id=${account_id}` : "";
    return request<import("@/types").Email>(`/emails/${id}${qs}`);
  },
  stats: (account_id?: string) => {
    const qs = account_id ? `?account_id=${account_id}` : "";
    return request<EmailStats>(`/emails/stats${qs}`);
  },
  bulk: (email_ids: string[], action: import("@/types").BulkAction, label_id?: string, account_id?: string) => {
    const qs = account_id ? `?account_id=${account_id}` : "";
    return request<import("@/types").BulkActionResponse>(`/emails/bulk${qs}`, {
      method: "POST",
      body: JSON.stringify({ email_ids, action, label_id }),
    });
  },
  action: (email_id: string, action: import("@/types").BulkAction, label_id?: string, account_id?: string) => {
    const qs = account_id ? `?account_id=${account_id}` : "";
    return request<import("@/types").BulkActionResponse>(`/emails/${email_id}/action${qs}`, {
      method: "POST",
      body: JSON.stringify({ email_ids: [email_id], action, label_id }),
    });
  },
  getBody: (email_id: string, account_id?: string) => {
    const qs = account_id ? `?account_id=${account_id}` : "";
    return request<EmailBodyResponse>(`/emails/${email_id}/body${qs}`);
  },
  getThread: (email_id: string, account_id?: string) => {
    const qs = account_id ? `?account_id=${account_id}` : "";
    return request<ThreadResponse>(`/emails/${email_id}/thread${qs}`);
  },
  send: (body: SendEmailRequest, account_id?: string) => {
    const qs = account_id ? `?account_id=${account_id}` : "";
    return request<SendEmailResponse>(`/emails/send${qs}`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  reply: (email_id: string, body: SendEmailRequest, account_id?: string) => {
    const qs = account_id ? `?account_id=${account_id}` : "";
    return request<SendEmailResponse>(`/emails/${email_id}/reply${qs}`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },
  searchSuggestions: (q: string, account_id?: string) => {
    const qs = new URLSearchParams({ q });
    if (account_id) qs.set("account_id", account_id);
    return request<string[]>(`/emails/search-suggestions?${qs.toString()}`);
  },
};

export const sync = {
  start: (force_full = false) =>
    request<StartSyncResponse>(`/sync/start${force_full ? "?force_full=true" : ""}`, { method: "POST" }),
  incremental: () => request<StartSyncResponse>("/sync/incremental", { method: "POST" }),
  status: () => request<SyncStatusResponse>("/sync/status"),
};

export const outlookSync = {
  start: (force_full = false) =>
    request<StartSyncResponse>(`/sync/outlook/start${force_full ? "?force_full=true" : ""}`, { method: "POST" }),
  // Outlook has no separate incremental endpoint — start() handles both full and incremental
  incremental: () =>
    request<StartSyncResponse>("/sync/outlook/start", { method: "POST" }),
  force: () => request<StartSyncResponse>("/sync/outlook/force", { method: "POST" }),
  status: () => request<SyncStatusResponse>("/sync/outlook/status"),
};

export const outlook = {
  folders: () => request<{ id: string; name: string; type: string }[]>("/outlook/folders"),
};

export const ai = {
  status: () => request<AIStatusResponse>("/ai/status"),
  summarize: (email_id: string) =>
    request<AISummarizeResponse>("/ai/summarize", {
      method: "POST",
      body: JSON.stringify({ email_id }),
    }),
  suggestLabels: (email_id: string) =>
    request<AISuggestLabelsResponse>("/ai/suggest-labels", {
      method: "POST",
      body: JSON.stringify({ email_id }),
    }),
  draftReply: (email_id: string, body?: string) =>
    request<AIDraftReplyResponse>("/ai/draft-reply", {
      method: "POST",
      body: JSON.stringify({ email_id, ...(body ? { body } : {}) }),
    }),
  nlSearch: (query: string) =>
    request<AINLSearchResponse>("/ai/search", {
      method: "POST",
      body: JSON.stringify({ query }),
    }),
  improve: (text: string, tone: string) =>
    request<AIImproveResponse>("/ai/improve", {
      method: "POST",
      body: JSON.stringify({ text, tone }),
    }),
};

export const rules = {
  list: () => request<Rule[]>("/rules"),
  create: (body: RuleCreate) =>
    request<Rule>("/rules", { method: "POST", body: JSON.stringify(body) }),
  get: (id: string) => request<Rule>(`/rules/${id}`),
  update: (id: string, body: RuleUpdate) =>
    request<Rule>(`/rules/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  toggle: (id: string, enabled: boolean) =>
    request<Rule>(`/rules/${id}/enabled?enabled=${enabled}`, { method: "PATCH" }),
  delete: (id: string) => request<void>(`/rules/${id}`, { method: "DELETE" }),
  run: (id: string, dryRun = false) =>
    request<RuleRunResponse>(`/rules/${id}/run?dry_run=${dryRun}`, { method: "POST" }),
  simulate: (body: RuleSimulateRequest) =>
    request<RuleSimulateResponse>("/rules/simulate", { method: "POST", body: JSON.stringify(body) }),
};
