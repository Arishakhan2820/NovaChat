import { StrictMode } from "react";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { GuestSessionProvider } from "./context/GuestSessionContext";
import { setAccessToken, setGuestSessionExpiredHandler, setGuestSessionId } from "./services/http";
import { clearGuestSession } from "./services/guest";

function createFakeBackend(failAnswer = false) {
  const state = {
    failAnswer,
    guestCreationCalls: 0,
    guestHeaders: [] as string[],
    apiCalls: [] as string[],
    chats: [] as Array<Record<string, unknown>>,
    documents: [
      { id: "d1", filename: "solar.pdf", file_size_bytes: 1000, page_count: 1, chunk_count: 1, status: "ready", error_message: null, created_at: "2026-01-01T00:00:00Z" },
    ],
    askCalls: 0,
    releaseAnswer: null as null | (() => void),
  };
  const now = "2026-01-01T00:00:00Z";
  const reply = (body: unknown, status = 200) =>
    new Response(status === 204 ? null : JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

  const fetchImpl = async (url: string, init?: RequestInit): Promise<Response> => {
    const method = init?.method ?? "GET";
    const path = new URL(url, window.location.origin).pathname.replace(/^\/api/, "");
    state.apiCalls.push(`${method} ${path}`);
    if (path === "/auth/guest" && method === "POST") {
      state.guestCreationCalls += 1;
      return reply({ guest_session_id: "guest-1", expires_in: 86400 }, 201);
    }

    if (path.startsWith("/chats") || path.startsWith("/documents")) {
      const sessionId = new Headers(init?.headers).get("X-Guest-Session-Id") ?? "";
      state.guestHeaders.push(sessionId);
      if (sessionId !== "guest-1") return reply({ detail: "Invalid or expired token" }, 401);
    }

    if (path === "/chats" && method === "GET") return reply({ items: state.chats, total: state.chats.length, limit: 100, offset: 0 });
    if (path === "/documents") return reply(state.documents);
    if (path === "/chats" && method === "POST") {
      const chat = { id: "c1", title: "New chat", created_at: now, updated_at: now };
      state.chats = [{ ...chat, message_count: 0, last_message_at: null }];
      return reply(chat, 201);
    }
    if (path === "/chats/c1/messages" && method === "POST") {
      state.askCalls += 1;
      if (state.failAnswer) return reply({ detail: "The language model failed to answer" }, 503);
      await new Promise<void>((resolve) => (state.releaseAnswer = resolve));
      return reply({
        chat_id: "c1",
        chat_title: "How long do solar panels last?",
        found_in_documents: true,
        user_message: { id: "m1", role: "user", content: "How long do solar panels last?", sources: [], created_at: now },
        assistant_message: {
          id: "m2", role: "assistant", content: "Most solar panels last **about 25 years** [1].", created_at: now,
          sources: [{ ref: 1, document_id: "d1", document_name: "solar.pdf", page_number: 1, chunk_index: 0, snippet: "Most solar panels last about 25 years.", relevance: 0.76 }],
        },
      }, 201);
    }
    return reply({ detail: `Unexpected request: ${method} ${path}` }, 500);
  };
  return { state, fetchImpl };
}

function renderApp(path = "/") {
  return render(
    <StrictMode>
      <MemoryRouter initialEntries={[path]}>
        <GuestSessionProvider>
          <App />
        </GuestSessionProvider>
      </MemoryRouter>
    </StrictMode>,
  );
}

beforeEach(() => {
  window.sessionStorage.clear();
  clearGuestSession();
  setAccessToken(null);
  setGuestSessionId(null);
  setGuestSessionExpiredHandler(null);
});

describe("NovaChat guest mode", () => {
  it("starts directly in chat and creates only one session under StrictMode", async () => {
    const backend = createFakeBackend();
    vi.stubGlobal("fetch", backend.fetchImpl);
    renderApp("/");

    expect(await screen.findByRole("heading", { name: "What would you like to know?" })).toBeInTheDocument();
    expect(screen.getByAltText("NovaChat AI Assistant")).toHaveAttribute("src", "/images/novachat-robot.png");
    expect(await screen.findByText("solar.pdf")).toBeInTheDocument();
    await waitFor(() => expect(backend.state.guestCreationCalls).toBe(1));
    expect(backend.state.apiCalls[0]).toBe("POST /auth/guest");
    expect(screen.queryByRole("button", { name: "Log out" })).not.toBeInTheDocument();
    expect(screen.queryByText("alice@example.com")).not.toBeInTheDocument();
    expect(backend.state.guestHeaders.length).toBeGreaterThan(0);
    expect(backend.state.guestHeaders.every((header) => header === "guest-1")).toBe(true);
  });

  it.each(["/login", "/register", "/forgot-password", "/forgot-password/reset"])(
    "redirects %s to the guest chat",
    async (path) => {
      vi.stubGlobal("fetch", createFakeBackend().fetchImpl);
      renderApp(path);

      expect(await screen.findByRole("heading", { name: "What would you like to know?" })).toBeInTheDocument();
      expect(screen.queryByRole("heading", { name: "Welcome back" })).not.toBeInTheDocument();
      expect(screen.queryByRole("heading", { name: "Create your account" })).not.toBeInTheDocument();
    },
  );

  it("preserves chat creation, question answering, and source display", async () => {
    const backend = createFakeBackend();
    vi.stubGlobal("fetch", backend.fetchImpl);
    renderApp("/");

    await userEvent.type(await screen.findByLabelText("Your question"), "How long do solar panels last?{Enter}");

    expect(await screen.findByText("Thinking… 0s")).toBeInTheDocument();
    const indicator = screen.getByRole("status", { name: "NovaChat is generating a response" });
    expect(indicator.querySelectorAll(".typing-dot")).toHaveLength(3);
    expect(Array.from(indicator.querySelectorAll(".typing-dot")).map((dot) => (dot as HTMLElement).style.animationDelay)).toEqual([
      "0s",
      "0.18s",
      "0.36s",
    ]);
    expect(screen.getByText("How long do solar panels last?", { selector: "p" })).toBeInTheDocument();
    backend.state.releaseAnswer?.();

    const strong = await screen.findByText("about 25 years");
    expect(screen.queryByRole("status", { name: "NovaChat is generating a response" })).not.toBeInTheDocument();
    expect(strong.tagName).toBe("STRONG");
    const sourcesButton = screen.getByRole("button", { name: /Sources \(1\)/ });
    expect(sourcesButton).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(sourcesButton);
    expect(sourcesButton).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Most solar panels last about 25 years.", { selector: "blockquote" })).toBeInTheDocument();
    expect(backend.state.askCalls).toBe(1);

    const nav = screen.getByRole("navigation", { name: "Your chats" });
    expect(within(nav).getByRole("link", { name: "How long do solar panels last?" })).toHaveAttribute("href", "/chat/c1");
    expect(backend.state.guestHeaders.every((header) => header === "guest-1")).toBe(true);
  });

  it("replaces the typing indicator with an error after a failed request", async () => {
    vi.stubGlobal("fetch", createFakeBackend(true).fetchImpl);
    renderApp("/");

    await userEvent.type(await screen.findByLabelText("Your question"), "How long do solar panels last?{Enter}");

    expect(await screen.findByText("No answer this time")).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: "NovaChat is generating a response" })).not.toBeInTheDocument();
  });

  it("shows a friendly page for unknown non-auth routes", async () => {
    vi.stubGlobal("fetch", createFakeBackend().fetchImpl);
    renderApp("/nowhere/at/all");
    expect(await screen.findByText("Page not found")).toBeInTheDocument();
  });
});
