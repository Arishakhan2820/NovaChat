import { useCallback, useState } from "react";
import { useNavigate, useOutletContext, useParams } from "react-router-dom";
import { ChatHeader } from "../components/chat/ChatHeader";
import { EmptyChat } from "../components/chat/EmptyChat";
import { MessageInput } from "../components/chat/MessageInput";
import { MessageList } from "../components/chat/MessageList";
import { Button } from "../components/common/Button";
import { ErrorState } from "../components/common/ErrorState";
import { Skeleton } from "../components/common/Skeleton";
import type { AppShellContext } from "../components/layout/AppShell";
import { UploadButton } from "../components/sidebar/UploadButton";
import { useChatSession } from "../hooks/useChatSession";
import { useElapsedSeconds } from "../hooks/useElapsedSeconds";

/** One conversation: either the "new chat" welcome screen (/) or an existing chat (/chat/:chatId). */
export default function ChatPage() {
  const { chatId } = useParams<{ chatId: string }>();
  const { chats, documents, openSidebar } = useOutletContext<AppShellContext>();
  const navigate = useNavigate();
  const [draft, setDraft] = useState("");

  const goToChat = useCallback((id: string) => navigate(`/chat/${id}`), [navigate]);
  const session = useChatSession({ chatId, onChatCreated: chats.addChat, onAnswered: chats.recordAnswer, goToChat });
  const elapsedSeconds = useElapsedSeconds(session.busy);

  const title = chats.chats.find((c) => c.id === chatId)?.title ?? "New chat";
  const { loadState } = session;

  function handleSend(text: string) {
    setDraft("");
    session.send(text);
  }

  let content;
  if (loadState.status === "loading") {
    content = (
      <div className="mx-auto w-full max-w-3xl space-y-4 px-4 py-8" role="status" aria-label="Loading messages">
        <Skeleton className="ml-auto h-12 w-2/3" />
        <Skeleton className="h-24 w-4/5" />
        <Skeleton className="ml-auto h-12 w-1/2" />
      </div>
    );
  } else if (loadState.status === "error") {
    content = loadState.notFound ? (
      <ErrorState title="Chat not found" message="This chat does not exist or was deleted.">
        <Button onClick={() => navigate("/")}>Start a new chat</Button>
      </ErrorState>
    ) : (
      <ErrorState title="Couldn't open this chat" message={loadState.message} onRetry={session.reload} />
    );
  } else if (session.messages.length === 0 && !session.pending) {
    content = (
      <EmptyChat
        hasDocuments={documents.documents.length > 0}
        documentsLoading={documents.status === "loading"}
        uploadAction={<UploadButton documents={documents} variant="primary" className="mx-auto max-w-xs" />}
        onPickSuggestion={setDraft}
      />
    );
  } else {
    content = (
      <MessageList
        messages={session.messages}
        pending={session.pending}
        elapsedSeconds={elapsedSeconds}
        onRetry={session.retry}
        onDismiss={session.dismissFailure}
      />
    );
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <ChatHeader title={title} onOpenSidebar={openSidebar} onNewChat={() => navigate("/")} />
      <div className="min-h-0 flex-1 overflow-y-auto">{content}</div>
      <MessageInput
        value={draft}
        onChange={setDraft}
        onSubmit={handleSend}
        disabled={session.busy || loadState.status !== "ready"}
        placeholder={session.busy ? "Waiting for the answer…" : "Ask about your documents…"}
      />
    </div>
  );
}
