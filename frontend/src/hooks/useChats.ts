import { useCallback, useEffect, useState } from "react";
import { deleteChat, listChats, renameChat } from "../services/chats";
import type { ChatSummary } from "../services/types";
import { errorMessage } from "../utils/errors";

export type LoadStatus = "loading" | "ready" | "error";

/** The sidebar's chat list and the actions on it. */
export function useChats() {
  const [chats, setChats] = useState<ChatSummary[]>([]);
  const [status, setStatus] = useState<LoadStatus>("loading");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setStatus("loading");
    setError(null);
    try {
      setChats((await listChats()).items);
      setStatus("ready");
    } catch (err) {
      setError(errorMessage(err, "Could not load your chats."));
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const addChat = useCallback((chat: ChatSummary) => {
    setChats((prev) => [chat, ...prev.filter((c) => c.id !== chat.id)]);
  }, []);

  /** After an answer: new title (the server names a chat after its first question) and move to top. */
  const recordAnswer = useCallback((chatId: string, title: string) => {
    setChats((prev) => {
      const existing = prev.find((c) => c.id === chatId);
      if (!existing) return prev;
      const now = new Date().toISOString();
      const updated = { ...existing, title, message_count: existing.message_count + 2, updated_at: now, last_message_at: now };
      return [updated, ...prev.filter((c) => c.id !== chatId)];
    });
  }, []);

  const rename = useCallback(async (chatId: string, title: string) => {
    const updated = await renameChat(chatId, title);
    setChats((prev) => prev.map((c) => (c.id === chatId ? { ...c, title: updated.title } : c)));
  }, []);

  const remove = useCallback(async (chatId: string) => {
    await deleteChat(chatId);
    setChats((prev) => prev.filter((c) => c.id !== chatId));
  }, []);

  return { chats, status, error, reload: load, addChat, recordAnswer, rename, remove };
}

export type UseChats = ReturnType<typeof useChats>;
