import { FileQuestion } from "lucide-react";
import type { Message } from "../../services/types";
import { isNotFoundAnswer } from "../../utils/answers";
import { PandaAvatar } from "../brand/PandaAvatar";
import { MarkdownContent } from "./MarkdownContent";
import { SourcesPanel } from "./SourcesPanel";

interface MessageBubbleProps {
  message: Pick<Message, "role" | "content" | "sources">;
  /** Open the sources by default (used for the newest answer only). */
  sourcesOpen?: boolean;
}

export function MessageBubble({ message, sourcesOpen = false }: MessageBubbleProps) {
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

  const notFound = isNotFoundAnswer(message.content);
  return (
    <div className="flex items-start gap-3 animate-pop">
      <PandaAvatar className="mt-1" />
      <div className="min-w-0 max-w-[88%]">
        <div
          className={`rounded-2xl px-4 py-3 ${
            notFound ? "border border-accent/30 bg-surface" : "border border-transparent bg-transparent"
          }`}
        >
          {notFound && (
            <p className="mb-2 flex items-center gap-2 text-sm font-medium text-accent">
              <FileQuestion aria-hidden="true" className="h-4 w-4" />
              Not found in your documents
            </p>
          )}
          <MarkdownContent text={message.content} />
          {notFound && (
            <p className="mt-2 text-sm text-muted">Try rephrasing the question, or upload a PDF that covers this topic.</p>
          )}
        </div>
        <SourcesPanel sources={message.sources} defaultOpen={sourcesOpen} />
      </div>
    </div>
  );
}
