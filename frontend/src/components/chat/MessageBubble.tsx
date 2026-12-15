import type { Message } from "../../services/types";
import { PandaAvatar } from "../brand/PandaAvatar";
import { MarkdownContent } from "./MarkdownContent";

interface MessageBubbleProps {
  message: Pick<Message, "role" | "content">;
}

export function MessageBubble({ message }: MessageBubbleProps) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end animate-pop">
        {/* Plain text on purpose: what the user typed is never interpreted as markup. */}
        <p className="max-w-[85%] rounded-2xl rounded-br-md border border-line bg-surface-raised px-4 py-3 leading-relaxed whitespace-pre-wrap text-primary shadow-soft [overflow-wrap:anywhere]">
          {message.content}
        </p>
      </div>
    );
  }

  return (
    <div className="flex items-start gap-3 animate-pop">
      <PandaAvatar className="mt-1" />
      <div className="min-w-0 max-w-[88%]">
        <div className="rounded-2xl border border-transparent bg-transparent px-4 py-3">
          <MarkdownContent text={message.content} />
        </div>
      </div>
    </div>
  );
}
