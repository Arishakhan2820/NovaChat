import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { clearGuestSession, createGuestSession } from "./guest";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "/api").replace(/\/+$/, "");

beforeEach(() => {
  clearGuestSession();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("guest session API", () => {
  it("creates a guest session at the configured backend URL without duplicating /api", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ guest_session_id: "guest-1", expires_in: 86400 }), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(createGuestSession()).resolves.toBe("guest-1");

    expect(API_BASE).toBe("http://127.0.0.1:8001/api");
    expect(fetchMock.mock.calls[0][0]).toBe("http://127.0.0.1:8001/api/auth/guest");
  });
});
