import { request, refreshAccessToken, setAccessToken } from "./http";
import type { TokenResponse, User } from "./types";

export async function login(email: string, password: string): Promise<void> {
  const token = await request<TokenResponse>("/auth/login", {
    method: "POST",
    json: { email, password },
    auth: false,
  });
  setAccessToken(token.access_token);
}

export async function register(email: string, password: string): Promise<void> {
  await request<User>("/auth/register", { method: "POST", json: { email, password }, auth: false });
}

export function fetchMe(): Promise<User> {
  return request<User>("/auth/me");
}

/** Called once when the app starts: the HttpOnly cookie may still hold a valid session. */
export async function restoreSession(): Promise<User> {
  await refreshAccessToken();
  return fetchMe();
}

export async function logout(): Promise<void> {
  try {
    await request<void>("/auth/logout", { method: "POST", auth: false });
  } catch {
    // Logging out must always work locally, even if the server cannot be reached.
  } finally {
    setAccessToken(null);
  }
}
