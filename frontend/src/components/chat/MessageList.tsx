import { useEffect, useRef } from "react";
import type { PendingQuestion } from "../../hooks/useChatSession";
import type { Message } from "../../services/types";
import { Button } from "../common/Button";
import { ErrorState } from "../common/ErrorState";
import { MessageBubble } from "./MessageBubble";
import { TypingIndicator } from "./TypingIndicator";

interface MessageListProps {
  messages: Message[];
  pending: PendingQuestion | null;
  elapsedSeconds: number;
  onRetry: () => void;
  onDismiss: () => void;
}

export function MessageList({ messages, pending, elapsedSeconds, onRetry, onDismiss }: MessageListProps) {
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end" });
  }, [messages.length, pending?.status]);

  return (
    // role="log" + aria-live: screen readers announce new answers politely.
    <div role="log" aria-live="polite" aria-relevant="additions" className="mx-auto flex w-full max-w-4xl flex-col gap-7 px-4 py-8 sm:px-7">
      {messages.map((message) => (
        <MessageBubble key={message.id} message={message} />
      ))}

      {pending && (
        <>
          <MessageBubble message={{ role: "user", content: pending.text, sources: [] }} />
          {pending.status === "sending" ? (
            <TypingIndicator seconds={elapsedSeconds} />
          ) : (
            <div className="rounded-2xl border border-danger/30 bg-surface px-4">
              <ErrorState compact title="No answer this time" message={pending.error ?? "Something went wrong."} onRetry={onRetry}>
                <Button variant="ghost" onClick={onDismiss}>
                  Dismiss
                </Button>
              </ErrorState>
            </div>
          )}
        </>
      )}
      <div ref={endRef} />
    </div>
  );
}
