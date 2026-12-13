import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  ApiError,
  getAccessToken,
  refreshAccessToken,
  request,
  setAccessToken,
  setGuestSessionExpiredHandler,
  setGuestSessionId,
  setSessionExpiredHandler,
} from "./http";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/+$/, "");

function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", ...headers } });
}

function apiPath(path: string): string {
  return `${new URL(API_BASE, window.location.origin).pathname.replace(/\/+$/, "")}${path}`;
}

function requestPath(url: string): string {
  return new URL(url, window.location.origin).pathname;
}

function authHeader(init: RequestInit | undefined): string | null {
  return new Headers(init?.headers).get("Authorization");
}

beforeEach(() => {
  setAccessToken(null);
  setGuestSessionId(null);
  setSessionExpiredHandler(null);
  setGuestSessionExpiredHandler(null);
});

afterEach(() => {
  vi.useRealTimers();
});

describe("request()", () => {
  it("uses the configured port for chat and document requests", async () => {
    const fetchMock = vi.fn().mockImplementation(async () => json({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    await request("/chats", { guest: true });
    await request("/documents", { guest: true });

    expect(API_BASE).toBe("http://127.0.0.1:8001/api");
    expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([
      "http://127.0.0.1:8001/api/chats",
      "http://127.0.0.1:8001/api/documents",
    ]);
  });

  it("attaches the access token and sends cookies", async () => {
    setAccessToken("tok-1");
    const fetchMock = vi.fn().mockResolvedValue(json({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    await request("/chats");

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe(`${API_BASE}/chats`);
    expect(authHeader(init)).toBe("Bearer tok-1");
    expect(init.credentials).toBe("include");
  });

  it("sends no token when auth is false (login/register)", async () => {
    setAccessToken("tok-1");
    const fetchMock = vi.fn().mockResolvedValue(json({ access_token: "x" }));
    vi.stubGlobal("fetch", fetchMock);

    await request("/auth/login", { method: "POST", json: { email: "a@b.co", password: "pw" }, auth: false });

    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(authHeader(init)).toBeNull();
    expect(init.body).toBe(JSON.stringify({ email: "a@b.co", password: "pw" }));
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
  });

  it("attaches the guest-session header without changing multipart bodies", async () => {
    setGuestSessionId("guest-secret");
    const formData = new FormData();
    formData.append("file", new Blob(["pdf"]), "file.pdf");
    const fetchMock = vi.fn().mockResolvedValue(json({ id: "doc-1" }, 201));
    vi.stubGlobal("fetch", fetchMock);

    await request("/documents/upload", { method: "POST", formData, guest: true });

    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect(new Headers(init.headers).get("X-Guest-Session-Id")).toBe("guest-secret");
    expect(init.body).toBe(formData);
    expect(new Headers(init.headers).has("Content-Type")).toBe(false);
  });

  it("renews and retries an expired guest session without attempting JWT refresh", async () => {
    setGuestSessionId("expired-guest");
    const onExpired = vi.fn(async () => setGuestSessionId("replacement-guest"));
    setGuestSessionExpiredHandler(onExpired);
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (requestPath(url) === apiPath("/chats")) {
        return new Headers(init?.headers).get("X-Guest-Session-Id") === "replacement-guest"
          ? json({ items: [] })
          : json({ detail: "Invalid or expired token" }, 401);
      }
      return json({}, 500);
    });
    vi.stubGlobal("fetch", fetchMock);

    await expect(request("/chats", { guest: true })).resolves.toEqual({ items: [] });

    expect(onExpired).toHaveBeenCalledOnce();
    expect(fetchMock.mock.calls.map(([url]) => url)).toEqual([`${API_BASE}/chats`, `${API_BASE}/chats`]);
    expect(fetchMock.mock.calls.map(([, init]) => new Headers((init as RequestInit).headers).get("X-Guest-Session-Id"))).toEqual([
      "expired-guest",
      "replacement-guest",
    ]);
  });

  it("does not refresh JWT after a guest request returns 401", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json({ detail: "Invalid or expired token" }, 401));
    vi.stubGlobal("fetch", fetchMock);

    await expect(request("/chats", { guest: true })).rejects.toMatchObject({ status: 401 });

    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it("on 401 refreshes the token once and retries the request with the new token", async () => {
    setAccessToken("old");
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (requestPath(url) === apiPath("/auth/refresh")) return json({ access_token: "new", token_type: "bearer", expires_in: 900 });
      return authHeader(init) === "Bearer new" ? json({ items: [] }) : json({ detail: "Invalid or expired token" }, 401);
    });
    vi.stubGlobal("fetch", fetchMock);

    await expect(request("/chats")).resolves.toEqual({ items: [] });

    expect(fetchMock.mock.calls.map((c) => c[0])).toEqual([
      `${API_BASE}/chats`,
      `${API_BASE}/auth/refresh`,
      `${API_BASE}/chats`,
    ]);
    expect(getAccessToken()).toBe("new");
  });

  it("shares ONE refresh between simultaneous 401s (the backend treats two refreshes as theft)", async () => {
    setAccessToken("old");
    let refreshCalls = 0;
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (requestPath(url) === apiPath("/auth/refresh")) {
        refreshCalls += 1;
        await new Promise((resolve) => setTimeout(resolve, 20));
        return json({ access_token: "new", token_type: "bearer", expires_in: 900 });
      }
      return authHeader(init) === "Bearer new" ? json({ ok: 1 }) : json({ detail: "expired" }, 401);
    });
    vi.stubGlobal("fetch", fetchMock);

    const results = await Promise.all([request("/a"), request("/b"), request("/c")]);

    expect(results).toHaveLength(3);
    expect(refreshCalls).toBe(1);
  });

  it("logs the user out (calls the handler) when the refresh itself is refused", async () => {
    setAccessToken("old");
    const onExpired = vi.fn();
    setSessionExpiredHandler(onExpired);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        requestPath(url) === apiPath("/auth/refresh")
          ? json({ detail: "Invalid or expired token" }, 401)
          : json({}, 401),
      ),
    );

    await expect(request("/chats")).rejects.toMatchObject({ status: 401, message: "Your session has expired. Please log in again." });

    expect(onExpired).toHaveBeenCalledOnce();
    expect(getAccessToken()).toBeNull();
  });

  it("does NOT log the user out when the refresh fails only because the network is down", async () => {
    setAccessToken("old");
    const onExpired = vi.fn();
    setSessionExpiredHandler(onExpired);
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (requestPath(url) === apiPath("/auth/refresh")) throw new TypeError("Failed to fetch");
        return json({}, 401);
      }),
    );

    await expect(request("/chats")).rejects.toMatchObject({ code: "network" });
    expect(onExpired).not.toHaveBeenCalled();
  });

  it("does not try to refresh for auth:false requests (a wrong password is just a 401)", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json({ detail: "Invalid email or password" }, 401));
    vi.stubGlobal("fetch", fetchMock);

    await expect(request("/auth/login", { method: "POST", json: {}, auth: false })).rejects.toMatchObject({
      status: 401,
      message: "Invalid email or password",
    });
    expect(fetchMock).toHaveBeenCalledOnce();
  });
});

describe("error handling", () => {
  it("turns a validation error list into one readable sentence", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        json({ detail: [{ loc: ["body", "password"], msg: "Value error, Password must contain at least one digit", type: "value_error" }] }, 422),
      ),
    );
    await expect(request("/auth/register", { method: "POST", json: {}, auth: false })).rejects.toThrow("Password must contain at least one digit");
  });

  it("reads Retry-After so the UI can say when to try again", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ detail: "Too many requests." }, 429, { "Retry-After": "42" })));
    await expect(request("/documents/upload", { method: "POST" })).rejects.toMatchObject({ status: 429, retryAfterSeconds: 42 });
  });

  it("returns undefined for 204 No Content", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    await expect(request<void>("/chats/1", { method: "DELETE" })).resolves.toBeUndefined();
  });

  it("explains a network failure in plain words", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(request("/chats")).rejects.toMatchObject({ code: "network", message: expect.stringContaining("backend") });
  });

  it("gives up after the timeout", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (_url: string, init: RequestInit) =>
          new Promise((_resolve, reject) => {
            init.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
          }),
      ),
    );
    const promise = request("/slow", { timeoutMs: 1000 });
    const assertion = expect(promise).rejects.toMatchObject({ code: "timeout" });
    await vi.advanceTimersByTimeAsync(1000);
    await assertion;
  });

  it("ApiError carries status and code", () => {
    const error = new ApiError("x", 503);
    expect(error).toMatchObject({ status: 503, code: "http", retryAfterSeconds: null });
  });
});

describe("refreshAccessToken()", () => {
  it("stores the new token", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ access_token: "fresh", token_type: "bearer", expires_in: 900 })));
    await expect(refreshAccessToken()).resolves.toBe("fresh");
    expect(getAccessToken()).toBe("fresh");
  });
});
