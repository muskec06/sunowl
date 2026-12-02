/** Fetch wrapper for the SunOwl API: cookies (httpOnly JWT), uniform error body, one silent refresh on 401. */

export interface ErrorBody {
  error: { code: string; message: string; request_id?: string; details?: unknown };
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly requestId?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type Fetch = typeof fetch;

/** All API paths are requested under this prefix; the dev/reverse proxy strips it (D-041). */
export const API_PREFIX = "/api";
let refreshing: Promise<boolean> | null = null;

async function refresh(f: Fetch): Promise<boolean> {
  // Single-flight: concurrent 401s share one refresh call.
  refreshing ??= f(`${API_PREFIX}/auth/refresh`, { method: "POST", credentials: "include" })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

async function toError(res: Response): Promise<ApiError> {
  try {
    const body = (await res.json()) as Partial<ErrorBody>;
    if (body.error) return new ApiError(res.status, body.error.code, body.error.message, body.error.request_id);
  } catch {
    /* not JSON */
  }
  return new ApiError(res.status, `http_${res.status}`, res.statusText || "request failed");
}

export interface RequestOptions {
  method?: string;
  body?: unknown;
  signal?: AbortSignal;
  /** Internal: retry after refresh only once. */
  retry?: boolean;
  fetchImpl?: Fetch;
}

export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const f = opts.fetchImpl ?? fetch;
  const init: RequestInit = { method: opts.method ?? "GET", credentials: "include", signal: opts.signal };
  if (opts.body !== undefined) {
    init.body = JSON.stringify(opts.body);
    init.headers = { "Content-Type": "application/json" };
  }
  const res = await f(API_PREFIX + path, init);
  if (res.status === 401 && opts.retry !== false && !path.startsWith("/auth/login") && path !== "/auth/refresh") {
    if (await refresh(f)) return api<T>(path, { ...opts, retry: false });
  }
  if (!res.ok) throw await toError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
