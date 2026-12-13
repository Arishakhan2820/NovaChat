import { useState } from "react";
import type { UseChats } from "../../hooks/useChats";
import type { ChatSummary } from "../../services/types";
import { errorMessage } from "../../utils/errors";
import { Button } from "../common/Button";
import { ConfirmDialog } from "../common/ConfirmDialog";
import { Skeleton } from "../common/Skeleton";
import { ChatListItem } from "./ChatListItem";

interface ChatListProps {
  chats: UseChats;
  activeChatId: string | undefined;
  onNavigate: () => void;
  onActiveChatDeleted: () => void;
}

export function ChatList({ chats, activeChatId, onNavigate, onActiveChatDeleted }: ChatListProps) {
  const [toDelete, setToDelete] = useState<ChatSummary | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  async function confirmDelete() {
    if (!toDelete) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await chats.remove(toDelete.id);
      if (toDelete.id === activeChatId) onActiveChatDeleted();
      setToDelete(null);
    } catch (err) {
      setDeleteError(errorMessage(err, "Could not delete this chat."));
    } finally {
      setDeleting(false);
    }
  }

  if (chats.status === "loading") {
    return (
      <div className="space-y-2 px-2" aria-label="Loading chats" role="status">
        {[0, 1, 2].map((i) => (
          <Skeleton key={i} className="mx-2 h-10" />
        ))}
      </div>
    );
  }

  if (chats.status === "error") {
    return (
      <div role="alert" className="px-4 text-sm text-muted">
        <p className="mb-2">{chats.error}</p>
        <Button variant="onNavy" onClick={() => void chats.reload()} className="px-4 py-1.5">
          Try again
        </Button>
      </div>
    );
  }

  if (chats.chats.length === 0) {
    return <p className="px-4 text-sm leading-6 text-muted">No chats yet. Ask your first question!</p>;
  }

  return (
    <>
      <ul className="space-y-1 px-1">
        {chats.chats.map((chat) => (
          <ChatListItem
            key={chat.id}
            chat={chat}
            active={chat.id === activeChatId}
            onNavigate={onNavigate}
            onRename={(title) => chats.rename(chat.id, title)}
            onDelete={() => {
              setDeleteError(null);
              setToDelete(chat);
            }}
          />
        ))}
      </ul>
      <ConfirmDialog
        open={toDelete !== null}
        title="Delete this chat?"
        message={`"${toDelete?.title ?? ""}" and all its messages will be removed. Your PDFs stay untouched.`}
        confirmLabel="Delete chat"
        busy={deleting}
        error={deleteError}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setToDelete(null)}
      />
    </>
  );
}
