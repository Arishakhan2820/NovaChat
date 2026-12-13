import { request, setGuestSessionId } from "./http";
import type { GuestSessionResponse } from "./types";

const STORAGE_KEY = "novachat_guest_session";

let creationInFlight: Promise<string> | null = null;
let currentGuestSessionId: string | null = null;

function readStoredSession(): string | null {
  try {
    return window.sessionStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function storeSession(sessionId: string | null): void {
  currentGuestSessionId = sessionId;
  setGuestSessionId(sessionId);
  try {
    if (sessionId) window.sessionStorage.setItem(STORAGE_KEY, sessionId);
    else window.sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // The in-memory session remains usable when browser storage is unavailable.
  }
}

export function getCurrentGuestSessionId(): string | null {
  if (!currentGuestSessionId) {
    const stored = readStoredSession();
    if (stored) {
      currentGuestSessionId = stored;
      setGuestSessionId(stored);
    }
  }
  return currentGuestSessionId;
}

export function clearGuestSession(): void {
  storeSession(null);
}

export function createGuestSession(): Promise<string> {
  if (creationInFlight) return creationInFlight;

  const creation = request<GuestSessionResponse>("/auth/guest", {
    method: "POST",
    auth: false,
    guest: false,
  }).then((result) => {
    if (typeof result.guest_session_id !== "string" || !result.guest_session_id) {
      throw new Error("The server returned an invalid guest session.");
    }
    storeSession(result.guest_session_id);
    return result.guest_session_id;
  });

  creationInFlight = creation.finally(() => {
    creationInFlight = null;
  });
  return creationInFlight;
}

export async function initializeGuestSession(): Promise<string> {
  const existing = getCurrentGuestSessionId();
  return existing ?? createGuestSession();
}

export async function renewGuestSession(): Promise<string> {
  storeSession(null);
  return createGuestSession();
}
