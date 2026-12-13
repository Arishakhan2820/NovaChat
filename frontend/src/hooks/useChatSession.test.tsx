import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../services/chats";
import { ApiError } from "../services/http";
import type { AskResponse, ChatSummary, Message } from "../services/types";
import { useChatSession } from "./useChatSession";

vi.mock("../services/chats");

const NOW = "2026-01-01T00:00:00Z";
const chat: ChatSummary = { id: "c1", title: "New chat", created_at: NOW, updated_at: NOW, message_count: 0, last_message_at: null };

function message(id: string, role: "user" | "assistant", content: string): Message {
  return { id, role, content, sources: [], created_at: NOW };
}

const answer: AskResponse = {
  chat_id: "c1",
  chat_title: "What are solar panels?",
  found_in_documents: true,
  user_message: message("m1", "user", "What are solar panels?"),
  assistant_message: message("m2", "assistant", "They convert sunlight."),
};

function setup(chatId?: string) {
  const handlers = { onChatCreated: vi.fn(), onAnswered: vi.fn(), goToChat: vi.fn() };
  const hook = renderHook(({ id }) => useChatSession({ chatId: id, ...handlers }), { initialProps: { id: chatId } });
  return { ...hook, handlers };
}

beforeEach(() => {
  vi.mocked(api.createChat).mockResolvedValue(chat);
  vi.mocked(api.askQuestion).mockResolvedValue(answer);
});

describe("useChatSession", () => {
  it("creates a chat on the first question, shows both messages and moves to the new chat", async () => {
    const { result, handlers } = setup(undefined);

    act(() => result.current.send("What are solar panels?"));
    expect(result.current.busy).toBe(true);
    expect(result.current.pending?.status).toBe("sending");

    await waitFor(() => expect(result.current.messages).toHaveLength(2));
    expect(api.createChat).toHaveBeenCalledOnce();
    expect(api.askQuestion).toHaveBeenCalledWith("c1", "What are solar panels?");
    expect(handlers.onChatCreated).toHaveBeenCalledWith(chat);
    expect(handlers.onAnswered).toHaveBeenCalledWith("c1", "What are solar panels?");
    expect(handlers.goToChat).toHaveBeenCalledWith("c1");
    expect(result.current.pending).toBeNull();
    expect(result.current.busy).toBe(false);
  });

  it("ignores empty questions and a second question while one is running", async () => {
    let finish: (value: AskResponse) => void = () => {};
    vi.mocked(api.askQuestion).mockReturnValue(new Promise((resolve) => (finish = resolve)));
    const { result } = setup(undefined);

    act(() => result.current.send("   "));
    expect(api.createChat).not.toHaveBeenCalled();

    act(() => result.current.send("first"));
    act(() => result.current.send("second"));
    await waitFor(() => expect(api.askQuestion).toHaveBeenCalledOnce());

    await act(async () => finish(answer));
    expect(api.createChat).toHaveBeenCalledOnce();
  });

  it("keeps the question on failure and retries WITHOUT creating a second chat", async () => {
    vi.mocked(api.askQuestion).mockImplementationOnce(async () => { throw new ApiError("Cannot reach the local LLM server. Start llama-server", 503); });
    const { result } = setup(undefined);

    act(() => result.current.send("What are solar panels?"));
    await waitFor(() => expect(result.current.pending?.status).toBe("failed"));
    expect(result.current.pending?.error).toMatch(/llama-server/);
    expect(result.current.pending?.text).toBe("What are solar panels?");
    expect(result.current.messages).toHaveLength(0);

    act(() => result.current.retry());
    await waitFor(() => expect(result.current.messages).toHaveLength(2));
    expect(api.createChat).toHaveBeenCalledOnce();
    expect(vi.mocked(api.askQuestion).mock.calls.map((call) => call[0])).toEqual(["c1", "c1"]);
  });

  it("can dismiss a failed question", async () => {
    vi.mocked(api.askQuestion).mockImplementation(async () => { throw new ApiError("nope", 503); });
    const { result } = setup(undefined);
    act(() => result.current.send("hello"));
    await waitFor(() => expect(result.current.pending?.status).toBe("failed"));
    act(() => result.current.dismissFailure());
    expect(result.current.pending).toBeNull();
  });

  it("loads the history of an existing chat", async () => {
    vi.mocked(api.getChat).mockResolvedValue({
      ...chat, message_count: 2, limit: 200, offset: 0,
      messages: [answer.user_message, answer.assistant_message],
    });
    const { result } = setup("c1");
    expect(result.current.loadState.status).toBe("loading");
    await waitFor(() => expect(result.current.loadState.status).toBe("ready"));
    expect(result.current.messages).toHaveLength(2);
  });

  it("reports a chat that does not exist", async () => {
    vi.mocked(api.getChat).mockImplementation(async () => { throw new ApiError("Chat not found", 404); });
    const { result } = setup("missing");
    await waitFor(() => expect(result.current.loadState.status).toBe("error"));
    expect(result.current.loadState).toMatchObject({ notFound: true, message: "Chat not found" });
  });

  it("asks inside the open chat without creating a new one", async () => {
    vi.mocked(api.getChat).mockResolvedValue({ ...chat, message_count: 0, limit: 200, offset: 0, messages: [] });
    const { result, handlers } = setup("c1");
    await waitFor(() => expect(result.current.loadState.status).toBe("ready"));

    act(() => result.current.send("What are solar panels?"));
    await waitFor(() => expect(result.current.messages).toHaveLength(2));

    expect(api.createChat).not.toHaveBeenCalled();
    expect(handlers.goToChat).not.toHaveBeenCalled(); // already in the right chat
  });
});
