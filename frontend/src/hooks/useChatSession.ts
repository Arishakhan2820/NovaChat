import { useCallback, useEffect, useRef, useState } from "react";
import { askQuestion, createChat, getChat } from "../services/chats";
import { ApiError } from "../services/http";
import type { ChatSummary, Message } from "../services/types";
import { errorMessage, friendlyAskError } from "../utils/errors";

export interface PendingQuestion {
  text: string;
  /** The chat that was open when the question was sent (undefined = the "new chat" screen). */
  origin: string | undefined;
  /** The chat the question really goes to (set once a new chat has been created). */
  target: string | undefined;
  status: "sending" | "failed";
  error?: string;
}

export type LoadState = { status: "loading" } | { status: "ready" } | { status: "error"; message: string; notFound: boolean };

interface Options {
  chatId: string | undefined;
  onChatCreated: (chat: ChatSummary) => void;
  onAnswered: (chatId: string, title: string) => void;
  goToChat: (chatId: string) => void;
}

/** Everything about ONE open conversation: loading history, sending a question, retrying. */
export function useChatSession({ chatId, onChatCreated, onAnswered, goToChat }: Options) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [loadState, setLoadState] = useState<LoadState>(chatId ? { status: "loading" } : { status: "ready" });
  const [pending, setPending] = useState<PendingQuestion | null>(null);
  const [reloadCounter, setReloadCounter] = useState(0);

  const loadedFor = useRef<string | undefined>(undefined);
  const currentChat = useRef<string | undefined>(chatId);
  const busy = useRef(false);
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    currentChat.current = chatId;
    if (!chatId) {
      loadedFor.current = undefined;
      setMessages([]);
      setLoadState({ status: "ready" });
      return;
    }
    if (loadedFor.current === chatId && reloadCounter === 0) return; // we just created it: already in memory

    let cancelled = false;
    setLoadState({ status: "loading" });
    setMessages([]);
    getChat(chatId)
      .then((detail) => {
        if (cancelled) return;
        loadedFor.current = chatId;
        setMessages(detail.messages);
        setLoadState({ status: "ready" });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setLoadState({
          status: "error",
          message: errorMessage(err, "Could not load this chat."),
          notFound: err instanceof ApiError && err.status === 404,
        });
      });
    return () => {
      cancelled = true;
    };
  }, [chatId, reloadCounter]);

  const run = useCallback(
    async (text: string, existingTarget: string | undefined) => {
      const origin = chatId;
      busy.current = true;
      setPending({ text, origin, target: existingTarget, status: "sending" });
      let target = existingTarget ?? chatId;
      try {
        if (!target) {
          const created = await createChat();
          target = created.id;
          onChatCreated(created);
          if (mounted.current) setPending((p) => (p ? { ...p, target } : p));
        }
        const answer = await askQuestion(target, text);
        onAnswered(target, answer.chat_title);
        if (!mounted.current) return;
        if (currentChat.current === origin) {
          // Still looking at the screen the question came from: show the new messages right away.
          loadedFor.current = target;
          setMessages((prev) => [...prev, answer.user_message, answer.assistant_message]);
          if (!origin) goToChat(target);
        }
        setPending(null);
      } catch (err) {
        if (mounted.current) {
          setPending({ text, origin, target, status: "failed", error: friendlyAskError(err) });
        }
      } finally {
        busy.current = false;
      }
    },
    [chatId, onChatCreated, onAnswered, goToChat],
  );

  const send = useCallback(
    (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || busy.current) return;
      void run(trimmed, undefined);
    },
    [run],
  );

  const retry = useCallback(() => {
    if (!pending || pending.status !== "failed" || busy.current) return;
    void run(pending.text, pending.target);
  }, [pending, run]);

  const dismissFailure = useCallback(() => setPending(null), []);
  const reload = useCallback(() => setReloadCounter((n) => n + 1), []);

  const pendingHere = pending && pending.origin === chatId ? pending : null;

  return {
    messages,
    loadState,
    pending: pendingHere,
    busy: pending?.status === "sending",
    send,
    retry,
    dismissFailure,
    reload,
  };
}
