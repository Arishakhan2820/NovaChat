/**
 * The one place that talks to the network.
 *
 * - Access token lives in MEMORY only (never localStorage): an XSS bug cannot steal a stored token.
 * - The refresh token is an HttpOnly cookie managed by the browser; we only call /auth/refresh.
 * - Authenticated requests share one JWT refresh on 401; guest requests renew their guest session
 *   instead and never send refresh requests.
 */
import type { TokenResponse } from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/+$/, "");
export const DEFAULT_TIMEOUT_MS = 30_000;

export type ApiErrorCode = "http" | "network" | "timeout";

export class ApiError extends Error {
  readonly status: number;
  readonly code: ApiErrorCode;
  readonly retryAfterSeconds: number | null;

  constructor(message: string, status: number, code: ApiErrorCode = "http", retryAfterSeconds: number | null = null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

let accessToken: string | null = null;
let sessionExpiredHandler: (() => void) | null = null;
let refreshInFlight: Promise<string> | null = null;
let guestSessionId: string | null = null;
let guestSessionExpiredHandler: (() => Promise<void>) | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function setGuestSessionId(sessionId: string | null): void {
  guestSessionId = sessionId;
}

export function getGuestSessionId(): string | null {
  return guestSessionId;
}

export function setGuestSessionExpiredHandler(handler: (() => Promise<void>) | null): void {
  guestSessionExpiredHandler = handler;
}

/** Kept for the retained authenticated UI and future auth-mode reactivation. */
export function setSessionExpiredHandler(handler: (() => void) | null): void {
  sessionExpiredHandler = handler;
}

function messageFromDetail(detail: unknown, fallback: string): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (item && typeof item.msg === "string" ? item.msg.replace(/^Value error, /, "") : null))
      .filter((m): m is string => Boolean(m));
    if (messages.length > 0) return messages.join(" ");
  }
  return fallback;
}

async function toApiError(response: Response): Promise<ApiError> {
  let detail: unknown;
  try {
    detail = ((await response.json()) as { detail?: unknown }).detail;
  } catch {
    detail = undefined;
  }
  const retryHeader = Number.parseInt(response.headers.get("Retry-After") ?? "", 10);
  return new ApiError(
    messageFromDetail(detail, `Request failed (${response.status})`),
    response.status,
    "http",
    Number.isFinite(retryHeader) ? retryHeader : null,
  );
}

async function send(
  path: string,
  init: RequestInit,
  timeoutMs: number,
  token: string | null,
  includeGuestSession: boolean,
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const headers = new Headers(init.headers);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (includeGuestSession && guestSessionId) headers.set("X-Guest-Session-Id", guestSessionId);
  try {
    return await fetch(`${API_BASE}${path}`, {
      ...init,
      headers,
      credentials: "include", // preserve existing refresh-cookie behavior
      signal: controller.signal,
    });
  } catch {
    if (controller.signal.aborted) {
      throw new ApiError("The server took too long to respond.", 0, "timeout");
    }
    throw new ApiError("Cannot reach the server. Is the backend running?", 0, "network");
  } finally {
    clearTimeout(timer);
  }
}

/** Exchange the refresh cookie for a new access token. Concurrent callers share ONE request. */
export function refreshAccessToken(): Promise<string> {
  if (!refreshInFlight) {
    const attempt = (async () => {
      const response = await send("/auth/refresh", { method: "POST" }, DEFAULT_TIMEOUT_MS, null, false);
      if (!response.ok) throw await toApiError(response);
      const data = (await response.json()) as TokenResponse;
      accessToken = data.access_token;
      return data.access_token;
    })();
    refreshInFlight = attempt.finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

export interface RequestOptions {
  method?: string;
  json?: unknown;
  formData?: FormData;
  /** false for login/register/refresh: no token attached and no refresh-and-retry on 401. */
  auth?: boolean;
  /** Guest requests use the session header and never attempt JWT refresh. */
  guest?: boolean;
  timeoutMs?: number;
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", json, formData, auth = true, guest = false, timeoutMs = DEFAULT_TIMEOUT_MS } = options;
  const init: RequestInit = { method };
  if (json !== undefined) {
    init.body = JSON.stringify(json);
    init.headers = { "Content-Type": "application/json" };
  } else if (formData) {
    init.body = formData; // the browser sets the multipart boundary itself
  }

  const tokenUsed = auth && !guest ? accessToken : null;
  let response = await send(path, init, timeoutMs, tokenUsed, guest);

  if (response.status === 401 && guest && guestSessionExpiredHandler) {
    await guestSessionExpiredHandler();
    response = await send(path, init, timeoutMs, null, true);
  } else if (response.status === 401 && auth && !guest) {
    try {
      // Another request may already have refreshed the token while this one was in flight.
      const fresh = accessToken && accessToken !== tokenUsed ? accessToken : await refreshAccessToken();
      response = await send(path, init, timeoutMs, fresh, false);
    } catch (error) {
      if (error instanceof ApiError && error.code === "http") {
        accessToken = null;
        sessionExpiredHandler?.();
        throw new ApiError("Your session has expired. Please log in again.", 401);
      }
      throw error; // network trouble is not a reason to log the user out
    }
  }

  if (!response.ok) throw await toApiError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
